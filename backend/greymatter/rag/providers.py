"""Factories for LangChain Gemini embedding and chat model providers."""

from __future__ import annotations

from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

from greymatter.core.config import Settings
from greymatter.rag.exceptions import ConfigurationError


def build_embeddings(settings: Settings) -> Embeddings:
    """Create a GoogleGenerativeAIEmbeddings instance from settings."""
    if not settings.google_api_key:
        raise ConfigurationError(
            "GOOGLE_API_KEY is not set. Add it to your environment or .env file."
        )
    if not settings.gemini_embedding_model.strip():
        raise ConfigurationError("GEMINI_EMBEDDING_MODEL is not set.")

    return GoogleGenerativeAIEmbeddings(
        model=settings.gemini_embedding_model,
        google_api_key=settings.google_api_key,
        output_dimensionality=settings.gemini_embedding_dim,
    )


def build_chat_model(settings: Settings) -> BaseChatModel:
    """Create a ChatGoogleGenerativeAI instance from settings."""
    if not settings.google_api_key:
        raise ConfigurationError(
            "GOOGLE_API_KEY is not set. Add it to your environment or .env file."
        )
    if not settings.gemini_chat_model.strip():
        raise ConfigurationError(
            "GEMINI_CHAT_MODEL is not set. Specify an active Gemini model ID "
            "in your environment or .env file."
        )

    return ChatGoogleGenerativeAI(
        model=settings.gemini_chat_model,
        google_api_key=settings.google_api_key,
        temperature=0.0,
    )
