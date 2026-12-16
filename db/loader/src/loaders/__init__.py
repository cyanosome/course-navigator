"""Data Loaders for Course Navigator.

Responsible for ingesting structured course and curriculum data into target databases
(e.g., Neo4j Graph Database, PostgreSQL Relational Database).
"""

from src.loaders.graph.curriculum_loader import Neo4jCurriculumLoader, GraphLoadReport
from src.loaders.graph.requirements_loader import Neo4jRequirementsLoader

__all__ = [
    "Neo4jCurriculumLoader",
    "Neo4jRequirementsLoader",
    "GraphLoadReport",
]
