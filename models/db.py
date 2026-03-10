"""
Database layer: users, threads, messages.
Uses the same PostgreSQL instance as the vector store (different tables).
"""
import os
import uuid
from datetime import datetime, timezone
from typing import Generator

from sqlalchemy import (
    create_engine, Column, String, Text, DateTime, ForeignKey, JSON, text
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship, Session

CONNECTION = os.getenv(
    "POSTGRES_CONNECTION_STRING",
    "postgresql+psycopg://langchain:langchain@localhost:6024/rpg-helper",
)

engine = create_engine(CONNECTION, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


# ── ORM models ────────────────────────────────────────────────────────────────

class User(Base):
    __tablename__ = "rpg_users"
    id         = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    threads    = relationship("Thread", back_populates="user", cascade="all, delete-orphan")


class Thread(Base):
    __tablename__ = "rpg_threads"
    id         = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id    = Column(String, ForeignKey("rpg_users.id", ondelete="CASCADE"), nullable=False)
    label      = Column(String, nullable=False)
    chapter    = Column(String, nullable=False, default="global")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    user       = relationship("User", back_populates="threads")
    messages   = relationship("Message", back_populates="thread",
                              cascade="all, delete-orphan", order_by="Message.created_at")


class Message(Base):
    __tablename__ = "rpg_messages"
    id         = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    thread_id  = Column(String, ForeignKey("rpg_threads.id", ondelete="CASCADE"), nullable=False)
    role       = Column(String, nullable=False)          # "user" | "assistant"
    content    = Column(Text, nullable=False, default="")
    nodes      = Column(JSON, nullable=False, default=list)   # list of node names
    chunks     = Column(JSON, nullable=False, default=list)   # list of retrieved doc chunks
    cot        = Column(JSON, nullable=False, default=list)   # chain-of-thought trace
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    thread     = relationship("Thread", back_populates="messages")


# ── Init ──────────────────────────────────────────────────────────────────────

def init_db():
    Base.metadata.create_all(bind=engine)
    # ALTER TABLE migrations for columns added after the initial table creation.
    # Using IF NOT EXISTS so these are safe to run on every startup.
    _migrations = [
        "ALTER TABLE rpg_messages ADD COLUMN IF NOT EXISTS cot  JSON NOT NULL DEFAULT '[]'::json",
    ]
    with engine.begin() as conn:
        for sql in _migrations:
            conn.execute(text(sql))


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ── CRUD helpers ──────────────────────────────────────────────────────────────

def get_or_create_user(db: Session, user_id: str) -> User:
    user = db.get(User, user_id)
    if not user:
        user = User(id=user_id)
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def list_threads(db: Session, user_id: str) -> list[Thread]:
    return (
        db.query(Thread)
        .filter(Thread.user_id == user_id)
        .order_by(Thread.created_at.desc())
        .all()
    )


def create_thread(db: Session, user_id: str, thread_id: str,
                  label: str, chapter: str) -> Thread:
    get_or_create_user(db, user_id)
    thread = Thread(id=thread_id, user_id=user_id, label=label, chapter=chapter)
    db.add(thread)
    db.commit()
    db.refresh(thread)
    return thread


def delete_thread(db: Session, thread_id: str, user_id: str) -> bool:
    thread = db.query(Thread).filter(
        Thread.id == thread_id, Thread.user_id == user_id
    ).first()
    if not thread:
        return False
    db.delete(thread)
    db.commit()
    return True


def list_messages(db: Session, thread_id: str) -> list[Message]:
    return (
        db.query(Message)
        .filter(Message.thread_id == thread_id)
        .order_by(Message.created_at)
        .all()
    )


def upsert_message(db: Session, msg_id: str, thread_id: str, role: str,
                   content: str, nodes: list, chunks: list, cot: list = None) -> Message:
    msg = db.get(Message, msg_id)
    if msg:
        msg.content = content
        msg.nodes   = nodes
        msg.chunks  = chunks
        msg.cot     = cot or []
    else:
        msg = Message(id=msg_id, thread_id=thread_id, role=role,
                      content=content, nodes=nodes, chunks=chunks, cot=cot or [])
        db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg

