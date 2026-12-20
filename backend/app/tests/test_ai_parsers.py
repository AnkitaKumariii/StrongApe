import pytest

from app.services.food_scanner import FoodScannerService
from app.services.workout_routines import WorkoutRoutinesService


def _food(calories: str, protein: str, carbs: str, fat: str) -> str:
    return f"""FOOD ITEMS AND INGREDIENTS:
- Thali
- Rice

TOTAL NUTRITIONAL VALUES:
Calories: {calories}
Protein: {protein}
Carbohydrates: {carbs}
Fat: {fat}
Saturated fat: 9 g

HEALTH BENEFITS:
- Balanced meal

DIETARY CONCERNS:
- Contains dairy
"""


def test_food_thousands_separator_and_saturated_fat():
    result = FoodScannerService()._parse_analysis(_food("1,200 kcal", "45 g", "150 g", "38 g"))
    assert result["calories"] == 1200
    assert result["fat"] == 38  # not replaced by the saturated fat line
    assert result["food_items"] == ["Thali", "Rice"]


def test_food_zero_macros_are_valid():
    result = FoodScannerService()._parse_analysis(_food("95 kcal", "0.5 g", "25 g", "0 g"))
    assert result["fat"] == 0
    assert result["calories"] == 95


def test_food_ranges_use_the_midpoint():
    result = FoodScannerService()._parse_analysis(_food("300-400 kcal", "10 g", "40 g", "12 g"))
    assert result["calories"] == 350


@pytest.mark.parametrize("calories, protein", [("unknown", "10 g"), ("0 kcal", "10 g"), ("500 kcal", "n/a")])
def test_food_missing_or_zero_calories_is_an_error(calories, protein):
    with pytest.raises(ValueError):
        FoodScannerService()._parse_analysis(_food(calories, protein, "40 g", "12 g"))


def test_workout_sets_range_and_rest_time():
    text = """Warm-up:
- Jumping Jacks

Main Routine:
- Bench Press | Sets: 3-4 | Reps: 8-10 | Rest: 1:30
- Squat | Sets: 5 | Reps: 5 | Rest: 90s

Cool-down:
- Stretch
"""
    plan = WorkoutRoutinesService()._parse_workout_response(text)
    bench, squat = plan["main_routine"]
    assert (bench.sets, bench.reps, bench.rest) == (3, "8-10", "1:30")
    assert (squat.sets, squat.rest) == (5, "90s")
