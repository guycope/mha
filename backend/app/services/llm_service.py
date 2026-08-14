"""MHA RP Chatbot - LLM Service (Multi-provider via LiteLLM)"""
import litellm
from typing import List, Dict, Any, Optional
from app.config import settings
import json
import asyncio
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import os
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.token_tracking_service import track_token_usage

# Enable verbose logging for debugging
# litellm.set_verbose = True

PROMPTS_FILE = "/app/data/prompts.json"


def load_prompts() -> Dict[str, str]:
    """Load prompts from file or return defaults."""
    if os.path.exists(PROMPTS_FILE):
        try:
            with open(PROMPTS_FILE, 'r') as f:
                return json.load(f)
        except:
            pass
    # Fallback to seed data defaults
    try:
        from app.services.seed_data import MHA_PROMPTS
        return MHA_PROMPTS.copy()
    except:
        return {}


class LLMService:
    """Handles all LLM interactions with support for multiple providers."""

    def __init__(self):
        self.model = settings.litellm_model
        self.embedding_provider = settings.embedding_provider
        self.embedding_model = settings.embedding_model
        self._local_embedding_model = None

    def _get_local_embedding_model(self):
        """Lazy load local embedding model."""
        if self._local_embedding_model is None:
            try:
                from sentence_transformers import SentenceTransformer
                # Use a lightweight, fast model
                self._local_embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
            except ImportError:
                raise Exception(
                    "Local embeddings require sentence-transformers. "
                    "Install with: pip install sentence-transformers"
                )
        return self._local_embedding_model

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((litellm.RateLimitError, litellm.APIConnectionError)),
        reraise=True
    )
    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.8,
        max_tokens: int = 1024,
        response_format: Optional[Dict] = None,
        model: Optional[str] = None,
        stream: bool = False,
        db: Optional[AsyncSession] = None,
        user_id: Optional[int] = None,
        session_id: Optional[int] = None,
        chatbot_id: Optional[int] = None,
        action_type: Optional[str] = None,
    ):
        """Send a chat completion request to the configured LLM with retry logic."""
        # Use provided model or default
        model_to_use = model or self.model
        
        kwargs = {
            "model": model_to_use,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }
        if response_format:
            kwargs["response_format"] = response_format
        
        # Pass API key based on provider
        if model_to_use.startswith("openrouter/"):
            if settings.open_router_api_key:
                kwargs["api_key"] = settings.open_router_api_key
            else:
                raise Exception("OPEN_ROUTER_API_KEY not set in environment")

        try:
            if stream:
                # Return the streaming response object
                response = await litellm.acompletion(**kwargs)
                return response
            else:
                response = await litellm.acompletion(**kwargs)
                content = response.choices[0].message.content
                
                # Track token usage if db and user_id are provided
                if db and user_id and hasattr(response, 'usage') and response.usage:
                    try:
                        await track_token_usage(
                            db=db,
                            user_id=user_id,
                            model=model_to_use,
                            prompt_tokens=response.usage.prompt_tokens or 0,
                            completion_tokens=response.usage.completion_tokens or 0,
                            session_id=session_id,
                            chatbot_id=chatbot_id,
                            action_type=action_type,
                        )
                    except Exception as e:
                        # Don't fail the request if tracking fails
                        print(f"Warning: Failed to track token usage: {e}")
                
                # Handle None or empty responses - return empty string instead of raising
                if content is None:
                    return ""
                
                return content
        except Exception as e:
            # Capture full error details
            error_details = f"Model: {model_to_use}, Error type: {type(e).__name__}, Error: {str(e)}"
            
            # Provide helpful error messages
            if "nvidia/nemotron-3-ultra" in str(model_to_use):
                error_details = f"Nemotron Ultra model may not be available or rate limited. {error_details}"
            raise Exception(f"LLM chat error: {error_details}")

    async def embed(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for vector search."""
        try:
            if self.embedding_provider == "local":
                # Use local sentence-transformers
                model = self._get_local_embedding_model()
                embeddings = model.encode(texts, convert_to_numpy=True)
                return embeddings.tolist()
            elif self.embedding_provider == "openrouter":
                # Use OpenRouter embeddings via LiteLLM
                # OpenRouter requires the full model path
                response = await litellm.aembedding(
                    model=f"openrouter/{self.embedding_model}",
                    input=texts,
                    api_key=settings.open_router_api_key,
                )
                return [item["embedding"] for item in response.data]
            else:
                # Use OpenAI via LiteLLM
                response = await litellm.aembedding(
                    model=self.embedding_model,
                    input=texts,
                )
                return [item["embedding"] for item in response.data]
        except Exception as e:
            raise Exception(f"Embedding error: {str(e)}")

    async def generate_narration(
        self,
        system_prompt: str,
        player_action: str,
        context: Dict[str, Any],
        memories: List[Dict] = None,
        model: Optional[str] = None,
        action_type: str = "speak",
        chatbot_prompts: Optional[Dict[str, str]] = None,
        db: Optional[AsyncSession] = None,
        user_id: Optional[int] = None,
        session_id: Optional[int] = None,
        chatbot_id: Optional[int] = None,
    ) -> str:
        """Generate narrator response to player action."""
        # Use chatbot-specific prompts if provided, otherwise fall back to defaults
        prompts = chatbot_prompts or load_prompts()
        
        # Get action-type specific instruction (short supplement to the main system prompt)
        prompt_key = f"narrator_{action_type}"
        action_instruction = prompts.get(prompt_key, "")
        
        # Build the full system message: system_prompt (rich context) + action instruction
        full_system = system_prompt
        if action_instruction and action_instruction != system_prompt:
            full_system += f"\n\n--- Action-Specific Instructions ({action_type}) ---\n{action_instruction}"
        
        # Add difficulty level instructions
        difficulty_level = context.get("difficulty_level", 5)
        difficulty_instructions = {
            1: "\n\nDIFFICULTY: VERY EASY (1/10) - The world is extremely forgiving. Challenges are minimal, enemies are weak, and success is almost guaranteed. Focus on exploration and story rather than combat or obstacles.",
            2: "\n\nDIFFICULTY: EASY (2/10) - The world is forgiving. Challenges are manageable, enemies are relatively weak, and the player has a significant advantage. Success is likely with basic effort.",
            3: "\n\nDIFFICULTY: BELOW NORMAL (3/10) - The world is slightly forgiving. Challenges are present but manageable. The player has a moderate advantage. Success requires some effort but is still likely.",
            4: "\n\nDIFFICULTY: SLIGHTLY EASY (4/10) - The world is slightly easy. Challenges are present and require attention. The player has a slight advantage. Success requires moderate effort.",
            5: "\n\nDIFFICULTY: NORMAL (5/10) - The world is balanced. Challenges are fair and require appropriate effort. The player has neither advantage nor disadvantage. Success requires skill and strategy.",
            6: "\n\nDIFFICULTY: SLIGHTLY HARD (6/10) - The world is slightly challenging. Challenges are tougher and require careful planning. The player has a slight disadvantage. Success requires significant effort and good decisions.",
            7: "\n\nDIFFICULTY: HARD (7/10) - The world is challenging. Enemies are stronger, obstacles are more difficult, and mistakes have serious consequences. The player has a moderate disadvantage. Success requires excellent strategy and careful planning.",
            8: "\n\nDIFFICULTY: VERY HARD (8/10) - The world is very challenging. Challenges are severe, enemies are much stronger, and mistakes can be devastating. The player has a significant disadvantage. Success requires perfect execution and strategic thinking.",
            9: "\n\nDIFFICULTY: EXTREME (9/10) - The world is extremely hostile. Challenges are brutal, enemies are vastly superior, and even small mistakes can be catastrophic. The player has a major disadvantage. Success requires near-perfect play and exceptional strategy.",
            10: "\n\nDIFFICULTY: NIGHTMARE (10/10) - The world is relentlessly hostile. Challenges are overwhelming, enemies are vastly more powerful, and survival is uncertain. The player has a massive disadvantage. Success requires flawless execution, perfect strategy, and possibly some luck. Every decision matters critically."
        }
        full_system += difficulty_instructions.get(difficulty_level, difficulty_instructions[5])
        
        messages = [{"role": "system", "content": full_system}]

        # Add relevant memories
        if memories:
            memory_text = "\n".join([f"- {m['text']}" for m in memories])
            messages.append({
                "role": "system",
                "content": f"Relevant memories from the past:\n{memory_text}"
            })

        # Add conversation summary for long sessions
        if context.get("conversation_summary"):
            messages.append({
                "role": "system",
                "content": f"Summary of earlier conversation:\n{context['conversation_summary']}"
            })

        # Add recent conversation
        if context.get("recent_messages"):
            for msg in context["recent_messages"]:
                messages.append({
                    "role": msg["role"],
                    "content": msg["content"]
                })

        # Add player action with action type indicator
        action_prefix = {
            "speak": "The player says:",
            "act": "The player does:",
            "examine": "The player examines/observes:",
            "think": "The player thinks (internally, others don't hear this):"
        }.get(action_type, "The player:")
        
        messages.append({
            "role": "user",
            "content": f"{action_prefix} {player_action}"
        })

        return await self.chat(
            messages, 
            temperature=0.85, 
            max_tokens=4095, 
            model=model,
            db=db,
            user_id=user_id,
            session_id=session_id,
            chatbot_id=chatbot_id,
            action_type="narration",
        )

    async def generate_narration_stream(
        self,
        system_prompt: str,
        player_action: str,
        context: Dict[str, Any],
        memories: List[Dict] = None,
        model: Optional[str] = None,
        action_type: str = "speak",
        chatbot_prompts: Optional[Dict[str, str]] = None,
    ):
        """Generate streaming narrator response to player action."""
        # Use chatbot-specific prompts if provided, otherwise fall back to defaults
        prompts = chatbot_prompts or load_prompts()
        
        # Get action-type specific instruction
        prompt_key = f"narrator_{action_type}"
        action_instruction = prompts.get(prompt_key, "")
        
        # Build the full system message
        full_system = system_prompt
        if action_instruction and action_instruction != system_prompt:
            full_system += f"\n\n--- Action-Specific Instructions ({action_type}) ---\n{action_instruction}"
        
        # Add difficulty level instructions
        difficulty_level = context.get("difficulty_level", 5)
        difficulty_instructions = {
            1: "\n\nDIFFICULTY: VERY EASY (1/10) - The world is extremely forgiving. Challenges are minimal, enemies are weak, and success is almost guaranteed. Focus on exploration and story rather than combat or obstacles.",
            2: "\n\nDIFFICULTY: EASY (2/10) - The world is forgiving. Challenges are manageable, enemies are relatively weak, and the player has a significant advantage. Success is likely with basic effort.",
            3: "\n\nDIFFICULTY: BELOW NORMAL (3/10) - The world is slightly forgiving. Challenges are present but manageable. The player has a moderate advantage. Success requires some effort but is still likely.",
            4: "\n\nDIFFICULTY: SLIGHTLY EASY (4/10) - The world is slightly easy. Challenges are present and require attention. The player has a slight advantage. Success requires moderate effort.",
            5: "\n\nDIFFICULTY: NORMAL (5/10) - The world is balanced. Challenges are fair and require appropriate effort. The player has neither advantage nor disadvantage. Success requires skill and strategy.",
            6: "\n\nDIFFICULTY: SLIGHTLY HARD (6/10) - The world is slightly challenging. Challenges are tougher and require careful planning. The player has a slight disadvantage. Success requires significant effort and good decisions.",
            7: "\n\nDIFFICULTY: HARD (7/10) - The world is challenging. Enemies are stronger, obstacles are more difficult, and mistakes have serious consequences. The player has a moderate disadvantage. Success requires excellent strategy and careful planning.",
            8: "\n\nDIFFICULTY: VERY HARD (8/10) - The world is very challenging. Challenges are severe, enemies are much stronger, and mistakes can be devastating. The player has a significant disadvantage. Success requires perfect execution and strategic thinking.",
            9: "\n\nDIFFICULTY: EXTREME (9/10) - The world is extremely hostile. Challenges are brutal, enemies are vastly superior, and even small mistakes can be catastrophic. The player has a major disadvantage. Success requires near-perfect play and exceptional strategy.",
            10: "\n\nDIFFICULTY: NIGHTMARE (10/10) - The world is relentlessly hostile. Challenges are overwhelming, enemies are vastly more powerful, and survival is uncertain. The player has a massive disadvantage. Success requires flawless execution, perfect strategy, and possibly some luck. Every decision matters critically."
        }
        full_system += difficulty_instructions.get(difficulty_level, difficulty_instructions[5])
        
        messages = [{"role": "system", "content": full_system}]

        # Add relevant memories
        if memories:
            memory_text = "\n".join([f"- {m['text']}" for m in memories])
            messages.append({
                "role": "system",
                "content": f"Relevant memories from the past:\n{memory_text}"
            })

        # Add conversation summary for long sessions
        if context.get("conversation_summary"):
            messages.append({
                "role": "system",
                "content": f"Summary of earlier conversation:\n{context['conversation_summary']}"
            })

        # Add recent conversation
        if context.get("recent_messages"):
            for msg in context["recent_messages"]:
                messages.append({
                    "role": msg["role"],
                    "content": msg["content"]
                })

        # Add player action with action type indicator
        action_prefix = {
            "speak": "The player says:",
            "act": "The player does:",
            "examine": "The player examines/observes:",
            "think": "The player thinks (internally, others don't hear this):"
        }.get(action_type, "The player:")
        
        messages.append({
            "role": "user",
            "content": f"{action_prefix} {player_action}"
        })

        # Get streaming response
        response = await self.chat(messages, temperature=0.85, max_tokens=4095, model=model, stream=True)
        
        # Yield chunks
        async for chunk in response:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    async def generate_character_dialogue(
        self,
        character_profile: Dict[str, Any],
        situation: str,
        player_action: str,
        memories: List[Dict] = None,
    ) -> str:
        """Generate dialogue for a specific character."""
        system_prompt = f"""You are roleplaying as {character_profile['name']}"""
        if character_profile.get("hero_name"):
            system_prompt += f" (Hero name: {character_profile['hero_name']})"
        system_prompt += ".\n\n"

        if character_profile.get("personality"):
            system_prompt += f"Personality: {character_profile['personality']}\n"
        if character_profile.get("speech_patterns"):
            system_prompt += f"Speech patterns: {character_profile['speech_patterns']}\n"
        if character_profile.get("background"):
            system_prompt += f"Background: {character_profile['background']}\n"

        system_prompt += "\nStay in character. Respond as they would speak and act."

        messages = [{"role": "system", "content": system_prompt}]

        if memories:
            memory_text = "\n".join([f"- {m['text']}" for m in memories[:3]])
            messages.append({
                "role": "system",
                "content": f"Your memories of interactions:\n{memory_text}"
            })

        messages.append({
            "role": "user",
            "content": f"Situation: {situation}\n\nPlayer says/does: {player_action}"
        })

        return await self.chat(messages, temperature=0.75, max_tokens=800)

    async def analyze_memory_worthiness(self, message: str, context: Dict, model: Optional[str] = None, action_type: str = "speak") -> bool:
        """Determine if a message should be stored in long-term memory."""
        prompts = load_prompts()
        prompt_template = prompts.get("memory_analysis", """Analyze if this message is important enough to remember long-term.
Consider: major plot points, character development, important decisions, emotional moments, world-changing events.

Message: {message}
Action type: {action_type}
Context: {context}

Respond with ONLY 'true' or 'false'.""")
        
        prompt = prompt_template.format(
            message=message,
            action_type=action_type,
            context=json.dumps(context)
        )

        response = await self.chat(
            [{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=10,
            model=model,
        )
        
        # Handle None response
        if response is None:
            return False
            
        return "true" in response.lower()

    async def generate_consequences(
        self,
        player_action: str,
        world_state: Dict,
        character_states: List[Dict],
        model: Optional[str] = None,
        action_type: str = "speak",
    ) -> Dict[str, Any]:
        """Generate consequences of player actions on the world."""
        prompts = load_prompts()
        prompt_template = prompts.get("consequences", """Based on this player action, what are the consequences?

Player action: {player_action}
Action type: {action_type}
Current world state: {world_state}
Active characters: {character_states}

Respond in JSON format:
{{
    "world_changes": {{"key": "value"}},
    "character_reactions": {{"character_name": "reaction"}},
    "new_events": ["event1", "event2"],
    "relationship_changes": {{"character_name": +/-number}}
}}""")
        
        prompt = prompt_template.format(
            player_action=player_action,
            action_type=action_type,
            world_state=json.dumps(world_state),
            character_states=json.dumps(character_states)
        )

        try:
            response = await self.chat(
                [{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=500,
                response_format={"type": "json_object"},
                model=model,
            )
            
            # Handle None or empty responses
            if response is None or response.strip() == "":
                return {"world_changes": {}, "character_reactions": {}, "new_events": [], "relationship_changes": {}}
            
            return json.loads(response)
        except Exception as e:
            # If JSON parsing fails or response is invalid, return empty consequences
            print(f"Warning: Failed to parse consequences response: {e}")
            return {"world_changes": {}, "character_reactions": {}, "new_events": [], "relationship_changes": {}}


llm_service = LLMService()
