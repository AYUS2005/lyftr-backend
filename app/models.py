from pydantic import BaseModel, Field, validator
from sqlalchemy import Column, String, Text, DateTime, func
from sqlalchemy.ext.declarative import declarative_base
import re

Base = declarative_base()

class MessageDB(Base):
    __tablename__ = "messages"
    
    message_id = Column(String, primary_key=True)
    from_msisdn = Column(String, nullable=False)
    to_msisdn = Column(String, nullable=False)
    ts = Column(String, nullable=False)
    text = Column(Text)
    created_at = Column(DateTime, server_default=func.now())

class WebhookReq(BaseModel):
    message_id: str = Field(..., min_length=1)
    from_: str = Field(..., alias="from")  # JSON me "from" aayega
    to: str = Field(...)
    ts: str = Field(...)
    text: str | None = Field(None, max_length=4096)

    @validator('from_', 'to')
    def validate_e164(cls, v):
        if not re.match(r'^\+\d+$', v):
            raise ValueError('Must be E.164 format (+ followed by digits)')
        return v

    @validator('ts')
    def validate_timestamp(cls, v):
        if not re.match(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$', v):
            raise ValueError('Must be ISO-8601 UTC with Z suffix')
        return v

    class Config:
        allow_population_by_field_name = True  # from_ alias ke liye
