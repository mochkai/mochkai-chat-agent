"""Creates the real Bedrock chat model from settings."""

from langchain_aws import ChatBedrockConverse
from langchain_core.language_models import BaseChatModel

from mochkai.settings import Settings


def make_chat_model(settings: Settings) -> BaseChatModel:
    """Create the Bedrock Converse chat model the Assistant runs on.

    AWS credentials are resolved by boto3 (environment, ``AWS_PROFILE``, SSO or a
    role), never from settings.

    Args:
        settings: The application settings (model choice, Region, limits).

    Returns:
        A ``ChatBedrockConverse`` for the selected Claude model.
    """
    return ChatBedrockConverse(
        model=settings.chat_model_id,
        region_name=settings.aws_region,
        max_tokens=settings.max_tokens,
        temperature=settings.temperature,
    )
