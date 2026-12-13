from fastapi import APIRouter

from app import locales

router = APIRouter()


@router.get("/languages")
def languages():
    """Names, speech codes and sample words of every language the server has a file for."""
    return locales.public()
