from pydantic import BaseModel, Field


class AICopilotAskRequest(BaseModel):
    question: str = Field(
        min_length=1,
        max_length=2000,
    )


class AICopilotAskResponse(BaseModel):
    answer: str