"""
POST /api/creative-image — generate the still images for one calendar post.

Story posts produce a single hero image; carousel posts go through the slide
planner (services/slide_planner.py) and produce N distinct slides. Image
generation itself runs through services/creative_images.py, which prefers
Nano Banana when GOOGLE_API_KEY is set and falls back to gpt-image-1.
"""

from fastapi import APIRouter, HTTPException

from app.schemas import CreativeImageRequest, CreativeImageResponse
from app.services.creative_images import generate_post_images

router = APIRouter(prefix="/api", tags=["creative-images"])


@router.post("/creative-image", response_model=CreativeImageResponse)
def post_creative_image(body: CreativeImageRequest) -> CreativeImageResponse:
    """Run image generation for one post. 503 = no LLM/image key, 502 = anything else."""
    try:
        images = generate_post_images(
            post=body.post,
            audience=body.audience_profile,
            num_images=body.num_images,
            reference_image_urls=body.reference_image_urls,
        )
        return CreativeImageResponse(images=images)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Creative image generation failed: {e!s}",
        ) from e
