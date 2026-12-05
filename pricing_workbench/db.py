"""Database connection and session helpers.

Set DATABASE_URL, for example:
  postgresql+psycopg://priceiq:password@localhost:5432/priceiq
SQLite is supported for local schema tests only.
"""
from __future__ import annotations

import os
from functools import lru_cache
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker


def database_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        try:
            import streamlit as st
            url = str(st.secrets.get("database", {}).get("url", "")).strip()
        except Exception:
            url = ""
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set it in the environment or "
            "Streamlit secrets as database.url and export it before running migrations."
        )
    # Render/Heroku-style URLs are normalized to the psycopg 3 driver.
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    url = database_url()
    kwargs = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


@lru_cache(maxsize=1)
def get_session_factory():
    return sessionmaker(bind=get_engine(), class_=Session, autoflush=False, expire_on_commit=False)


def session_scope():
    """Yield a transaction-scoped session; callers own the context manager."""
    return get_session_factory()()
