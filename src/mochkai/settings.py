"""Runtime settings for Mochkai, read from environment variables.

Every setting has a ``MOCHKAI_`` prefix, for example ``MOCHKAI_MODEL=sonnet``.
AWS credentials are never settings: boto3 finds them the usual way (environment,
``AWS_PROFILE``, SSO or an instance role). LangSmith tracing is also configured
outside these settings, through LangSmith's own ``LANGSMITH_*`` variables, which
LangChain reads directly.
"""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from mochkai.fallback import DEFAULT_CONTACT_URL, DEFAULT_FAQ_MAX_WORDS, DEFAULT_PORTFOLIO_URL

ModelChoice = Literal["haiku", "sonnet"]
"""The Claude family the Assistant runs on. Haiku is the cheap default."""

# Bedrock cross-Region (US geography) inference profile ids. Claude 5.x models are
# served only through inference profiles, and us-west-2 is a supported source Region
# for both of these (checked against the Bedrock model cards, 2026-12-06).
DEFAULT_HAIKU_MODEL_ID = "us.anthropic.claude-haiku-5-5"
DEFAULT_SONNET_MODEL_ID = "us.anthropic.claude-sonnet-5-5"


class Settings(BaseSettings):
    """Application settings, loaded from ``MOCHKAI_*`` environment variables.

    Attributes:
        aws_region: AWS Region for Bedrock calls. All resources live in us-west-2.
        model: Which Claude family to use: ``haiku`` (default) or ``sonnet``.
        haiku_model_id: Bedrock model or inference profile id used for ``haiku``.
        sonnet_model_id: Bedrock model or inference profile id used for ``sonnet``.
        max_tokens: Upper bound on tokens in one Assistant reply.
        temperature: Sampling temperature, or ``None`` to use the model default.
        knowledge_dir: Folder that holds the Knowledge Base.
        owner_name: How the Assistant refers to the Owner.
        contact_url: The portfolio contact page used in Contact Redirects, if known.
            Left unset, the system prompt describes the page without a URL and the
            Fallback Responder links a placeholder (see ``contact_page_url``).
        portfolio_url: The portfolio's home page, linked by the Fallback Responder's
            generic answer. The default is a placeholder.
        faq_max_words: Longest Visitor message, in words, that the router tries to
            answer from an FAQ rule. Longer messages always reach the Assistant.
    """

    model_config = SettingsConfigDict(env_prefix="MOCHKAI_", extra="ignore")

    aws_region: str = "us-west-2"
    model: ModelChoice = "haiku"
    haiku_model_id: str = DEFAULT_HAIKU_MODEL_ID
    sonnet_model_id: str = DEFAULT_SONNET_MODEL_ID
    max_tokens: int = Field(default=1024, gt=0)
    temperature: float | None = Field(default=None, ge=0.0, le=1.0)
    knowledge_dir: Path = Path("knowledge")
    owner_name: str = "Thiago"
    contact_url: str | None = None
    portfolio_url: str = DEFAULT_PORTFOLIO_URL
    faq_max_words: int = Field(default=DEFAULT_FAQ_MAX_WORDS, gt=0)

    @property
    def contact_page_url(self) -> str:
        """Return the contact page URL for links, falling back to a placeholder.

        Returns:
            ``contact_url`` if set, otherwise ``DEFAULT_CONTACT_URL``.
        """
        return self.contact_url or DEFAULT_CONTACT_URL

    @property
    def chat_model_id(self) -> str:
        """Return the Bedrock model id for the selected Claude family.

        Returns:
            The Haiku or Sonnet model id, depending on ``model``.
        """
        return self.sonnet_model_id if self.model == "sonnet" else self.haiku_model_id
