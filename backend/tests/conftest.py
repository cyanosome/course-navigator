"""Shared pytest setup for backend tests.

After Fail-Fast removal of hardcoded NEO4J_* defaults in `course_core.config`,
unit tests that construct `StdioServerParameters` for MCP agents without a live
Neo4j server fail with Pydantic ValidationError when NEO4J_* env vars are unset.
Provide test-only defaults before test modules import `course_core.config`,
without overriding explicitly configured environment variables.
"""

import os

os.environ.setdefault("NEO4J_URI", "bolt://localhost:7687")
os.environ.setdefault("NEO4J_USER", "neo4j")
os.environ.setdefault("NEO4J_PASSWORD", "test_password")
