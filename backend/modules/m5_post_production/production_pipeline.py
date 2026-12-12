"""End-to-End Autonomous Production Pipeline Orchestrator (2026 Multi-Fragment Stack).

Executes:
1. Policy Guard check & auto-sanitization across all Italian texts.
2. Keyframe generation via Nano Banana Pro / real captures + Vision QA Gate auto-retry (`>= 8.5`).
3. Multi-Fragment Video resolution via `video_fragment_adapter` (Google Veo 3.1 / Higgsfield / Real CapCut Clips).
4. Post-Production:
   - `PHOTO_CAROUSEL` -> `carousel_builder` 1080x1920 clean CapCut/TikTok stroke slides (NO `1/6 ->`!).
   - `SHORT_VIDEO` -> `video_editor.render_hybrid_multifragment_video` (`1080x1920 @ 30fps H.264`).
5. SQLite persistence + `DeliveryPackage` ZIP & optional Telegram dispatch.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.config import settings
from backend.core import schemas
from backend.core.database import (
    get_campaign,
    get_product,
    save_campaign,
    save_campaign_asset,
)
from backend.modules.m4_director.content_planner import content_planner
from backend.modules.m4_director.video_provider_adapter import video_fragment_adapter
from backend.modules.m4_director.vision_qa_inspector import vision_qa_inspector
from backend.modules.m4_director.visual_composer import visual_composer
from backend.modules.m5_post_production.capcut_clip_library import capcut_clip_library
from backend.modules.m5_post_production.carousel_builder import carousel_builder
from backend.modules.m5_post_production.policy_guard import policy_guard
from backend.modules.m5_post_production.tts_engine import SynthesizedAudioTrack, tts_engine
from backend.modules.m5_post_production.video_editor import video_editor
from backend.modules.m6_delivery.package_builder import delivery_packager

logger = logging.getLogger(__name__)


class AutonomousProductionPipeline:
    """Manufactures QA-verified Carousels and Multi-Fragment Videos with zero fake UI."""

    async def render_campaign(
        self,
        campaign_id: str,
        auto_send_telegram: bool = False,
        variation_seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        camp_row = get_campaign(campaign_id)
        if not camp_row:
            raise ValueError(f"Campagna '{campaign_id}' non trovata.")

        product = get_product(camp_row["product_id"])
        if not product:
            raise ValueError(f"Prodotto '{camp_row['product_id']}' non trovato.")

        bp_dict = camp_row["slide_or_scene_blueprint_json"]
        blueprint = schemas.CampaignBlueprint.model_validate(bp_dict)
        selected_fmt = schemas.CampaignFormat(camp_row["selected_format"])

        # 1. Anti-Ban Policy Guard & Auto-Sanitization
        raw_headlines = [s.text_headline for s in blueprint.slides]
        raw_subs = [s.text_subheadline or "" for s in blueprint.slides]
        raw_voices = [s.voiceover_script or s.text_headline for s in blueprint.slides]
        raw_caption = [blueprint.seo_caption or blueprint.title_hook]

        head_policy = policy_guard.check_and_sanitize(raw_headlines, blueprint.campaign_mode)
        sub_policy = policy_guard.check_and_sanitize(raw_subs, blueprint.campaign_mode)
        voice_policy = policy_guard.check_and_sanitize(raw_voices, blueprint.campaign_mode)
        cap_policy = policy_guard.check_and_sanitize(raw_caption, blueprint.campaign_mode)

        for idx, slide in enumerate(blueprint.slides):
            slide.text_headline = head_policy.sanitized_texts[idx]
            slide.text_subheadline = sub_policy.sanitized_texts[idx] or None
            slide.voiceover_script = voice_policy.sanitized_texts[idx]
        blueprint.seo_caption = cap_policy.sanitized_texts[0]

        all_violations = (
            head_policy.violations
            + sub_policy.violations
            + voice_policy.violations
            + cap_policy.violations
        )

        # 2. Generate 1080x1920 Keyframes + Vision QA Gate
        raw_camp_dir = settings.RAW_GENERATIONS_DIR / campaign_id
        pkg_dir = settings.FINAL_PACKAGES_DIR / campaign_id
        raw_camp_dir.mkdir(parents=True, exist_ok=True)
        pkg_dir.mkdir(parents=True, exist_ok=True)

        validated_base_paths: List[Path] = []
        qa_scores: List[float] = []
        total_qa_attempts = 0

        for slide in blueprint.slides:
            base_target = raw_camp_dir / f"base_slide_{slide.slide_number:02d}.jpg"
            slide_ref = Path(slide.reference_image_path) if (slide.reference_image_path and Path(slide.reference_image_path).exists()) else None

            def _render_attempt(patch: Optional[str], sl=slide, out_p=base_target) -> Path:
                merged_prompt = f"{sl.ugc_prompt}. {patch}" if patch else sl.ugc_prompt
                return visual_composer.compose_slide_visual(
                    slide=sl,
                    product=product,
                    campaign_mode=blueprint.campaign_mode,
                    output_path=out_p,
                    prompt_override=merged_prompt,
                )

            valid_path, qa_res, attempts_used = vision_qa_inspector.run_with_auto_retry(
                render_fn=_render_attempt,
                campaign_mode=blueprint.campaign_mode,
                reference_asset_path=slide_ref,
                max_retries=2,
            )
            validated_base_paths.append(valid_path)
            qa_scores.append(qa_res.total_score)
            total_qa_attempts += attempts_used

            save_campaign_asset({
                "campaign_id": campaign_id,
                "asset_type": schemas.AssetType.AI_BASE_IMAGE.value,
                "file_path": str(valid_path),
                "sequence_order": slide.slide_number,
                "qa_score": qa_res.total_score,
            })

        avg_qa_score = round(sum(qa_scores) / max(len(qa_scores), 1), 2)

        # 3. Post-Production Rendering
        final_media_paths: List[Path] = []
        master_audio_path: Optional[Path] = None
        master_srt_path: Optional[Path] = None

        if selected_fmt == schemas.CampaignFormat.PHOTO_CAROUSEL:
            rendered_slides = carousel_builder.render_carousel(
                base_image_paths=validated_base_paths,
                slides=blueprint.slides,
                output_dir=pkg_dir,
            )
            for idx, spath in enumerate(rendered_slides, 1):
                save_campaign_asset({
                    "campaign_id": campaign_id,
                    "asset_type": schemas.AssetType.COMPOSITED_SLIDE.value,
                    "file_path": str(spath),
                    "sequence_order": idx,
                    "qa_score": avg_qa_score,
                })
            final_media_paths = rendered_slides
        else:
            # Resolve per-scene video fragments (Veo 3.1 / Higgsfield / Real CapCut Clips)
            scene_fragments: List[Optional[Path]] = []
            for slide, kf_path in zip(blueprint.slides, validated_base_paths):
                frag_out = raw_camp_dir / f"fragment_scene_{slide.slide_number:02d}.mp4"
                frag = video_fragment_adapter.obtain_scene_fragment(
                    slide=slide,
                    validated_keyframe_path=kf_path,
                    output_fragment_path=frag_out,
                )
                scene_fragments.append(frag)

            scene_tracks: Optional[List[SynthesizedAudioTrack]] = None
            if blueprint.audio_mode == schemas.AudioMode.SPOKEN_ITALIAN_VOICEOVER:
                scene_tracks = []
                for slide in blueprint.slides:
                    scene_audio_out = raw_camp_dir / f"voice_scene_{slide.slide_number:02d}.mp3"
                    track = await tts_engine.synthesize_scene_voiceover(
                        text=slide.voiceover_script or slide.text_headline,
                        output_audio_path=scene_audio_out,
                        voice_gender=blueprint.voice_gender,
                    )
                    scene_tracks.append(track)

            mp4_out = pkg_dir / f"tiktok_video_{campaign_id[:8]}.mp4"
            vid_path, aud_path, srt_path = video_editor.render_hybrid_multifragment_video(
                scene_video_fragments=scene_fragments,
                base_scene_images=validated_base_paths,
                slides=blueprint.slides,
                output_mp4_path=mp4_out,
                audio_mode=blueprint.audio_mode,
                scene_audio_tracks=scene_tracks,
                fps=30,
                variation_seed=variation_seed,
            )
            master_audio_path = aud_path
            master_srt_path = srt_path
            final_media_paths = [vid_path]

            save_campaign_asset({
                "campaign_id": campaign_id,
                "asset_type": schemas.AssetType.AUDIO_VOICE.value,
                "file_path": str(aud_path),
                "sequence_order": 1,
                "qa_score": avg_qa_score,
            })
            save_campaign_asset({
                "campaign_id": campaign_id,
                "asset_type": schemas.AssetType.SUBTITLE_TRACK.value,
                "file_path": str(srt_path),
                "sequence_order": 1,
                "qa_score": avg_qa_score,
            })
            save_campaign_asset({
                "campaign_id": campaign_id,
                "asset_type": schemas.AssetType.FINAL_VIDEO.value,
                "file_path": str(vid_path),
                "sequence_order": 1,
                "qa_score": avg_qa_score,
            })

        # 3b. Save 1-click Google AI Pro Web prompt pack (0€ extra for gemini.google.com / labs.google/flow)
        prompt_pack_path = pkg_dir / "gemini_pro_prompt_pack.json"
        prompt_pack = {
            "campaign_id": campaign_id,
            "creative_archetype": blueprint.creative_archetype.value,
            "instructions": (
                "Opzionale 0€ con il tuo Google AI Pro: incolla uno di questi prompt su "
                "gemini.google.com (Nano Banana) o labs.google/flow (Veo), poi trascina il file nella Drop-Zone."
            ),
            "scenes": [
                {
                    "scene": s.slide_number,
                    "headline": s.text_headline,
                    "image_prompt_nano_banana": s.ugc_prompt,
                    "video_prompt_google_flow": s.motion_prompt or s.ugc_prompt,
                    "reference_image": s.reference_image_path,
                }
                for s in blueprint.slides
            ],
        }
        prompt_pack_path.write_text(json.dumps(prompt_pack, indent=2, ensure_ascii=False), encoding="utf-8")

        # 4. Update Campaign & Build Delivery Package
        save_campaign({
            "id": campaign_id,
            "product_id": camp_row["product_id"],
            "recommended_format": camp_row["recommended_format"],
            "selected_format": selected_fmt.value,
            "title_hook": blueprint.title_hook,
            "slide_or_scene_blueprint_json": blueprint.model_dump(),
            "generation_prompts_json": camp_row["generation_prompts_json"],
            "qa_iterations_count": total_qa_attempts,
            "qa_final_score": avg_qa_score,
            "status": schemas.CampaignStatus.RENDERED.value,
            "telegram_message_id": camp_row.get("telegram_message_id"),
            "public_tiktok_url": camp_row.get("public_tiktok_url"),
        })

        delivery_pkg = delivery_packager.build_package(
            campaign_id=campaign_id,
            blueprint=blueprint,
            selected_format=selected_fmt,
            media_files=final_media_paths,
            package_dir=pkg_dir,
            audio_path=master_audio_path,
            subtitle_path=master_srt_path,
            auto_send_telegram=auto_send_telegram,
        )

        return {
            "campaign_id": campaign_id,
            "creative_archetype": blueprint.creative_archetype.value,
            "audio_mode": blueprint.audio_mode.value,
            "status": schemas.CampaignStatus.RENDERED.value,
            "qa_final_score": avg_qa_score,
            "qa_total_attempts": total_qa_attempts,
            "policy_violations_sanitized": all_violations,
            "prompt_pack": prompt_pack,
            "package": delivery_pkg,
        }

    async def generate_combinatorial_batch(
        self,
        product_id: str,
        count: int = 3,
        preferred_format: Optional[schemas.CampaignFormat] = None,
        audio_mode_override: Optional[schemas.AudioMode] = None,
        auto_send_telegram: bool = False,
    ) -> Dict[str, Any]:
        """Zero-cost Combinatorial Factory: produces N unique, anti-duplicate TikTok videos/carousels.

        Rotates across:
        - Distinct CreativeArchetypes & dynamic viral Italian hooks
        - Distinct Hook video clips (Drop-Zone + Downloads aesthetic pool)
        - Distinct Real App screen recordings / product captures
        - Distinct FFmpeg anti-duplicate variation seeds (crop, tempo, exposure, clean metadata)
        """
        clamped_count = max(1, min(int(count), 20))
        pool = capcut_clip_library.list_available_media_pool()
        hook_vids = [c["path"] for c in pool.get("hook_clips", []) if Path(c["path"]).suffix.lower() in {".mp4", ".mov", ".m4v"}]
        app_vids = [c["path"] for c in pool.get("app_clips", []) if Path(c["path"]).suffix.lower() in {".mp4", ".mov", ".m4v"}]

        angle_hints = [
            "Focus su errore comune che fa scottare senza abbronzarsi (curiosity hook)",
            "Focus su sfida tra amiche / classifica SunTan Map FOMO",
            "Focus su timer automatico fronte/schiena che ti sveglia quando girarti",
            "Focus estetico POV rilassato estivo con frasi cortissime CapCut",
            "Focus recensione sincera senza filtri scoperta per caso",
            "Focus risparmio tempo: ottieni il doppio del colore in metà ore",
            "Focus routine pre-spiaggia step veloce in 10 secondi",
            "Focus protezione intelligente fototipo e indice UV live",
        ]

        results: List[Dict[str, Any]] = []
        for idx in range(clamped_count):
            planned = content_planner.create_campaign_plan(
                product_id=product_id,
                preferred_format=preferred_format or schemas.CampaignFormat.SHORT_VIDEO,
                custom_angle_hint=angle_hints[idx % len(angle_hints)],
            )
            camp_id = planned["campaign_id"]
            camp_row = get_campaign(camp_id)
            if camp_row:
                bp_dict = camp_row["slide_or_scene_blueprint_json"]
                if audio_mode_override:
                    bp_dict["audio_mode"] = audio_mode_override.value

                # Combinatorial clip assignment: pick distinct hook & app clip per batch item
                slides_data = bp_dict.get("slides", [])
                for s_i, s_dict in enumerate(slides_data):
                    if s_i == 0 and hook_vids:
                        s_dict["real_video_clip_path"] = hook_vids[idx % len(hook_vids)]
                        s_dict["visual_type"] = "REAL_APP_CLIP"
                    elif s_i > 0 and app_vids and bp_dict.get("campaign_mode") == schemas.CampaignMode.APP_PROMO.value:
                        s_dict["real_video_clip_path"] = app_vids[(idx + s_i - 1) % len(app_vids)]
                        s_dict["visual_type"] = "REAL_APP_CLIP"

                save_campaign({
                    **camp_row,
                    "slide_or_scene_blueprint_json": bp_dict,
                })

            rendered = await self.render_campaign(
                campaign_id=camp_id,
                auto_send_telegram=auto_send_telegram,
                variation_seed=idx + 1,
            )
            zip_file = settings.FINAL_PACKAGES_DIR / camp_id / f"tiktok_package_{camp_id[:8]}.zip"
            results.append({
                "batch_index": idx + 1,
                "campaign_id": camp_id,
                "title_hook": planned["blueprint"].title_hook,
                "creative_archetype": rendered["creative_archetype"],
                "audio_mode": rendered["audio_mode"],
                "qa_final_score": rendered["qa_final_score"],
                "zip_path": str(zip_file),
                "media_file_paths": rendered["package"].media_file_paths,
            })

        return {
            "product_id": product_id,
            "requested_count": clamped_count,
            "generated_count": len(results),
            "cost_eur": 0.0,
            "items": results,
        }


production_pipeline = AutonomousProductionPipeline()
