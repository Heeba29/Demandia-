"""Point d'entrée : uvicorn src.demandia.main:app"""
from .api import create_app

app = create_app()
