import dotenv
import os
import asyncio
from pydantic import BaseModel, Field
from langchain.messages import HumanMessage
from langchain_ollama import OllamaLLM, ChatOllama
from langchain_core.tools import tool

dotenv.load_dotenv()

MODEL = os.getenv('MODEL_NAME')
MODEL_BASE_URL = os.getenv('MODEL_BASE_URL')

chat_model = ChatOllama(model=MODEL, base_url=MODEL_BASE_URL)

# class WorkoutSession(BaseModel):
#     exercises: list[str] = Field(description="Workout exercises throughout the session")
#     workout_time: int = Field(description="Time that the workout will approximately take")

# structured = chat_model.with_structured_output(schema=WorkoutSession, method="json_mode")


async def generate_simple_response(prompt: str, structured: bool = False) -> str:
    # Generate a simple chat response and return text content only
    response = await chat_model.ainvoke(prompt)
    # ChatOllama returns AIMessage
    return response.content if hasattr(response, "content") else str(response)

