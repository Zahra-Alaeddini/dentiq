
# Run inside backend container:
# docker compose exec backend python /app/scripts/test_scorer.py
# OR: docker compose exec backend python -c "..."

from app.pipeline.clinical_scorer import score_case, hit_to_raw

hit = score_case(
    "درد با سرما و شیرینی، تورم لثه و تب از دیروز",
    language="fa",
    vision_labels=["Caries"],
    structured={"fever": True, "swelling": True, "triggers": ["cold", "sweet"]},
    red_flag_level="urgent_24h",
)
print("HIT:", hit)
if hit:
    print("RAW:", hit_to_raw(hit, "fa"))
else:
    print("FAIL: score_case returned None")
