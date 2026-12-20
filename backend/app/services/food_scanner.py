import asyncio
import logging
import re

from typing import Optional

from fastapi import HTTPException

from app.schemas.food_scanner import FoodAnalysis, NutritionInfo
from app.services.gemini_client import generate_with_parts

logger = logging.getLogger(__name__)

ANALYSIS_PROMPT = """You are a professional nutritionist and food analyst specializing in visual food analysis. For ANY food image (simple or complex):

1. First, identify ALL ingredients and components
2. Then, considering the COMPLETE dish, provide TOTAL nutritional values
3. Follow this EXACT format:

FOOD ITEMS AND INGREDIENTS:
- [Dish name]
- [List all visible ingredients]
- [List garnishes/sides if any]

TOTAL NUTRITIONAL VALUES:
Calories: [X] kcal
Protein: [X] g
Carbohydrates: [X] g
Fat: [X] g

HEALTH BENEFITS:
- [List key benefits]

DIETARY CONCERNS:
- [List allergens or concerns]

IMPORTANT RULES:
- ALWAYS analyze the COMPLETE dish
- ALWAYS provide numerical values
- If exact values unknown, provide educated estimates
- Keep responses focused and concise
- For complex dishes, provide ONE total nutritional value

Analyze this food image and provide total nutritional values. If exact values are unknown, provide your best estimates based on visual analysis."""


class FoodScannerService:
    def _generate_analysis(self, content_type: str, image_content: bytes) -> str:
        return generate_with_parts(
            [
                ANALYSIS_PROMPT,
                {"mime_type": content_type, "data": image_content},
            ]
        )

    async def analyze_food_image(self, image_content: bytes, content_type: str) -> FoodAnalysis:

        logger.info("Processing image with content type: %s", content_type)
        logger.info("Image size: %s bytes", len(image_content))

        analysis_text = await asyncio.to_thread(
            self._generate_analysis,
            content_type,
            image_content,
        )

        logger.info("Raw analysis text (first 200 chars): %s...", analysis_text[:200])

        try:
            parsed_info = self._parse_analysis(analysis_text)
        except ValueError as exc:
            logger.warning("Could not parse food analysis: %s", exc)
            raise HTTPException(
                status_code=500,
                detail="Could not read the nutrition analysis. Please try another photo.",
            ) from exc

        return FoodAnalysis(
            food_items=parsed_info["food_items"],
            nutrition=NutritionInfo(
                calories=parsed_info["calories"],
                protein=parsed_info["protein"],
                carbs=parsed_info["carbs"],
                fat=parsed_info["fat"],
            ),
            health_benefits=parsed_info["health_benefits"],
            concerns=parsed_info["concerns"],
        )

    def _parse_analysis(self, text: str) -> dict:
        result = {
            "food_items": [],
            "calories": None,
            "protein": None,
            "carbs": None,
            "fat": None,
            "health_benefits": [],
            "concerns": [],
        }

        sections: dict[str, list[str]] = {}
        current_section = None

        for line in text.split("\n"):
            line = line.strip()
            if not line:
                continue

            lower_line = line.lower()
            if "food items and ingredients:" in lower_line:
                current_section = "items"
            elif "total nutritional values" in lower_line:
                current_section = "nutrition"
            elif "health benefits:" in lower_line:
                current_section = "benefits"
            elif "dietary concerns:" in lower_line:
                current_section = "concerns"

            if current_section:
                sections.setdefault(current_section, []).append(line)

        if "items" in sections:
            for line in sections["items"]:
                if line.strip().startswith(("-", "•", "*", "○")):
                    item = line.lstrip("- •*○").strip()
                    if item and not any(
                        x.lower() in item.lower() for x in ["food items", "ingredients"]
                    ):
                        result["food_items"].append(item)

        if "nutrition" in sections:
            for line in sections["nutrition"]:
                if ":" in line:
                    key, value = [x.strip() for x in line.split(":", 1)]
                    key = key.lower()
                    field = None
                    if "calories" in key:
                        field = "calories"
                    elif "protein" in key:
                        field = "protein"
                    elif "carbs" in key or "carbohydrates" in key:
                        field = "carbs"
                    elif "fat" in key:
                        field = "fat"
                    # Keep the first value, so a later "Saturated fat" line doesn't replace total fat.
                    if field and result[field] is None:
                        result[field] = self._extract_number(value)

        if "benefits" in sections:
            for line in sections["benefits"]:
                if line.strip().startswith(("-", "•", "*", "○")):
                    benefit = line.lstrip("- •*○").strip()
                    if benefit:
                        result["health_benefits"].append(benefit)

        if "concerns" in sections:
            for line in sections["concerns"]:
                if line.strip().startswith(("-", "•", "*", "○")):
                    concern = line.lstrip("- •*○").strip()
                    if concern:
                        result["concerns"].append(concern)

        # Every value must be present, but 0 g is a real answer (fruit has no fat,
        # black coffee has no protein). Only zero calories means a misread.
        missing = [k for k in ("calories", "protein", "carbs", "fat") if result[k] is None]
        if missing:
            raise ValueError(f"Missing nutrition values: {', '.join(missing)}")
        if result["calories"] <= 0:
            raise ValueError("Calories must be above zero")

        return result

    @staticmethod
    def _extract_number(text: str) -> Optional[float]:
        """First number in the text. "1,200" is 1200; a range like "300-400" is its midpoint."""
        cleaned = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
        range_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)", cleaned)
        if range_match:
            low, high = float(range_match.group(1)), float(range_match.group(2))
            return round((low + high) / 2, 1)
        match = re.search(r"\d+(?:\.\d+)?", cleaned)
        return float(match.group(0)) if match else None
