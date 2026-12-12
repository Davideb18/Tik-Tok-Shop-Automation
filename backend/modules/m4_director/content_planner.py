"""Dynamic Target-Driven Autonomous Director (Modulo 4).

NEVER generates repetitive clone campaigns:
- Builds a `ProductTruthSheet` first (target persona, visual invariants, real UI/product refs).
- Inspects previous campaigns for the same product (`list_campaigns`) and rotates across
  **8 Distinct Creative Archetypes** (`CreativeArchetype`) so every video/carousel tests a
  genuinely different psychological angle, framing, and audio style!
- Chooses dynamically between:
  1. `UGC_SELFIE_HANDHELD_APP` (girl holding phone in hand touching real GlowRay screen + talking)
  2. `POV_RELATABLE_PROBLEM_TO_DEMO` (candid beach POV -> real app usage cut, CapCut stroke style)
  3. `SOCIAL_COMPETITION_FOMO` (beating friends on leaderboard / SunTan Map)
  4. `MIRROR_TRYON_HONEST_FIT` (authentic bedroom/gym mirror Virtual Try-On)
  5. `WEEKLY_ROTATION_SERIES` ('5 giorni / 5 outfit' high-save Photo Carousel)
  6. `CLOSEUP_TEXTURE_AND_PROOF` (macro heavy cotton / material proof -> full fit)
  7. `MYTH_BUSTING_STORYTIME` (punchy conversational myth-buster)
  8. `AESTHETIC_SILENT_TREND` (pure visual + short CapCut stroke text + trending beat)
"""

import logging
import uuid
from typing import Any, Dict, List, Optional

from backend.config import settings
from backend.core import schemas
from backend.core.database import (
    get_competitor_analyses,
    get_product,
    list_campaigns,
    save_campaign,
)
from backend.core.gemini_client import gemini_client
from backend.modules.m1_knowledge_base.playbook_ingestor import playbook_ingestor
from backend.modules.m4_director.truth_sheet_builder import truth_sheet_builder

logger = logging.getLogger(__name__)

APP_PROMO_ARCHETYPE_ROTATION = [
    schemas.CreativeArchetype.UGC_SELFIE_HANDHELD_APP,
    schemas.CreativeArchetype.POV_RELATABLE_PROBLEM_TO_DEMO,
    schemas.CreativeArchetype.SOCIAL_COMPETITION_FOMO,
    schemas.CreativeArchetype.AESTHETIC_SILENT_TREND,
]

SHOP_ARCHETYPE_ROTATION = [
    schemas.CreativeArchetype.MIRROR_TRYON_HONEST_FIT,
    schemas.CreativeArchetype.WEEKLY_ROTATION_SERIES,
    schemas.CreativeArchetype.CLOSEUP_TEXTURE_AND_PROOF,
    schemas.CreativeArchetype.MYTH_BUSTING_STORYTIME,
]


class AutonomousContentPlanner:
    """Target-aware, anti-repetitive TikTok creative director."""

    def create_campaign_plan(
        self,
        product_id: str,
        preferred_format: Optional[schemas.CampaignFormat] = None,
        preferred_archetype: Optional[schemas.CreativeArchetype] = None,
        custom_angle_hint: Optional[str] = None
    ) -> Dict[str, Any]:
        product = get_product(product_id)
        if not product:
            raise ValueError(f"Prodotto '{product_id}' non trovato nel database.")

        truth_sheet = truth_sheet_builder.build_truth_sheet(product)
        campaign_mode = truth_sheet.campaign_mode

        # Anti-repetition: inspect past campaigns for this product to rotate creative archetype!
        past_campaigns = list_campaigns(product_id=product_id, limit=12)
        used_archetypes = [
            (c.get("slide_or_scene_blueprint_json") or {}).get("creative_archetype")
            for c in past_campaigns
        ]

        archetype = preferred_archetype or self._select_fresh_archetype(
            campaign_mode=campaign_mode,
            used_archetypes=used_archetypes,
            preferred_format=preferred_format,
            product_id=product_id,
        )

        comp_analyses = get_competitor_analyses(product_id)
        playbook_rules = playbook_ingestor.retrieve_context_for_campaign(
            query=f"{truth_sheet.canonical_name} {truth_sheet.target_persona} {archetype.value} {custom_angle_hint or ''}",
            niche=product["category"],
            top_k=5,
        )

        recommended_fmt, rationale = self._decide_format_for_archetype(
            archetype=archetype,
            campaign_mode=campaign_mode,
            comp_analyses=comp_analyses,
        )
        selected_fmt = preferred_format or recommended_fmt

        blueprint: Optional[schemas.CampaignBlueprint] = None
        if settings.GEMINI_API_KEY:
            try:
                blueprint = self._plan_via_gemini_pro(
                    product=product,
                    truth_sheet=truth_sheet,
                    archetype=archetype,
                    recommended_fmt=recommended_fmt,
                    selected_fmt=selected_fmt,
                    rationale=rationale,
                    comp_analyses=comp_analyses,
                    playbook_rules=playbook_rules,
                    custom_angle_hint=custom_angle_hint,
                )
            except Exception as e:
                logger.warning(f"Gemini planner fallback su blueprint dinamico ({e})")

        if blueprint is None:
            blueprint = (
                self._build_dynamic_app_blueprint(truth_sheet, archetype, recommended_fmt, selected_fmt, rationale)
                if campaign_mode == schemas.CampaignMode.APP_PROMO
                else self._build_dynamic_shop_blueprint(product, truth_sheet, archetype, recommended_fmt, selected_fmt, rationale)
            )

        campaign_id = str(uuid.uuid4())
        prompts_map = {f"slide_{s.slide_number}": s.ugc_prompt for s in blueprint.slides}

        save_campaign({
            "id": campaign_id,
            "product_id": product_id,
            "recommended_format": recommended_fmt.value,
            "selected_format": selected_fmt.value,
            "title_hook": blueprint.title_hook,
            "slide_or_scene_blueprint_json": blueprint.model_dump(),
            "generation_prompts_json": prompts_map,
            "qa_iterations_count": 0,
            "qa_final_score": None,
            "status": schemas.CampaignStatus.PLANNED.value,
        })

        return {
            "campaign_id": campaign_id,
            "product_id": product_id,
            "campaign_mode": campaign_mode.value,
            "creative_archetype": archetype.value,
            "recommended_format": recommended_fmt.value,
            "selected_format": selected_fmt.value,
            "truth_sheet": truth_sheet.model_dump(),
            "blueprint": blueprint,
        }

    @staticmethod
    def _select_fresh_archetype(
        campaign_mode: schemas.CampaignMode,
        used_archetypes: List[Optional[str]],
        preferred_format: Optional[schemas.CampaignFormat],
        product_id: Optional[str] = None,
    ) -> schemas.CreativeArchetype:
        pool = (
            APP_PROMO_ARCHETYPE_ROTATION
            if campaign_mode == schemas.CampaignMode.APP_PROMO
            else SHOP_ARCHETYPE_ROTATION
        )
        if preferred_format == schemas.CampaignFormat.PHOTO_CAROUSEL and campaign_mode == schemas.CampaignMode.TIKTOK_SHOP:
            pool = [schemas.CreativeArchetype.WEEKLY_ROTATION_SERIES, schemas.CreativeArchetype.MIRROR_TRYON_HONEST_FIT] + pool

        # 1. Explore untested archetypes first so we build real performance signal
        for candidate in pool:
            if candidate.value not in used_archetypes:
                return candidate

        # 2. Exploit highest-ROI archetype from Module 7 Memory (avoid repeating immediate last one)
        try:
            from backend.modules.m7_continuous_memory.memory_loop import evolutionary_memory
            leaderboard = evolutionary_memory.get_archetype_leaderboard(product_id=product_id)
            valid_values = {a.value for a in pool}
            last_used = used_archetypes[0] if used_archetypes else None
            for entry in leaderboard:
                arch_val = entry["archetype"]
                if arch_val in valid_values and entry.get("roi_score", 0) > 0 and arch_val != last_used:
                    return schemas.CreativeArchetype(arch_val)
        except Exception:
            pass

        return pool[len(used_archetypes) % len(pool)]

    @staticmethod
    def _decide_format_for_archetype(
        archetype: schemas.CreativeArchetype,
        campaign_mode: schemas.CampaignMode,
        comp_analyses: List[Dict[str, Any]]
    ) -> tuple:
        if archetype in [
            schemas.CreativeArchetype.UGC_SELFIE_HANDHELD_APP,
            schemas.CreativeArchetype.POV_RELATABLE_PROBLEM_TO_DEMO,
            schemas.CreativeArchetype.SOCIAL_COMPETITION_FOMO,
            schemas.CreativeArchetype.AESTHETIC_SILENT_TREND,
        ]:
            return (
                schemas.CampaignFormat.SHORT_VIDEO,
                f"Archetipo '{archetype.value}': sul target giovane mobile converte meglio un video breve "
                "multi-frammento (3-4 clip da 4s con ragazza/UGC + telefono o schermata vera dell'app).",
            )
        if archetype == schemas.CreativeArchetype.WEEKLY_ROTATION_SERIES:
            return (
                schemas.CampaignFormat.PHOTO_CAROUSEL,
                "Archetipo serie multi-slide: Photo Mode massimizza swipe e salvataggi mostrando fit e varianti reali.",
            )
        if comp_analyses and sum(1 for c in comp_analyses if c.get("media_type") == "VIDEO") > len(comp_analyses) // 2:
            return (
                schemas.CampaignFormat.SHORT_VIDEO,
                "I competitor vincenti per questo prodotto ottengono più trazione con recensioni video brevi allo specchio.",
            )
        return (
            schemas.CampaignFormat.PHOTO_CAROUSEL,
            "Photo Mode iPhone autentico (zero artefatti di movimento sul capo reale e altissimo tempo di lettura).",
        )

    def _plan_via_gemini_pro(
        self,
        product: Dict[str, Any],
        truth_sheet: schemas.ProductTruthSheet,
        archetype: schemas.CreativeArchetype,
        recommended_fmt: schemas.CampaignFormat,
        selected_fmt: schemas.CampaignFormat,
        rationale: str,
        comp_analyses: List[Dict[str, Any]],
        playbook_rules: List[str],
        custom_angle_hint: Optional[str]
    ) -> schemas.CampaignBlueprint:
        refs_info = "\n".join(f"- {p}" for p in truth_sheet.reference_image_paths[:5]) or "Nessun file ref"
        clips_info = "\n".join(f"- {p}" for p in truth_sheet.real_video_clip_paths[:4]) or "Nessuna clip"

        prompt = (
            "Sei un Creative Director esperto di TikTok Italia e AI UGC iper-realistico.\n"
            f"MODALITÀ: {truth_sheet.campaign_mode.value}\n"
            f"ARCHETIPO OBBLIGATORIO PER VARIETÀ CREATIVA: {archetype.value}\n"
            f"PRODOTTO / APP: {truth_sheet.canonical_name}\n"
            f"TARGET PSICOLOGICO: {truth_sheet.target_persona}\n"
            f"LEVE EMOTIVE: {truth_sheet.emotional_triggers}\n"
            f"VINCOLI VISIVI OBBLIGATORI (TRUTH SHEET): {truth_sheet.visual_invariants}\n"
            f"ERRORI VIETATI: {truth_sheet.forbidden_hallucinations}\n"
            f"REFERENCE IMAGES DISPONIBILI:\n{refs_info}\n"
            f"CLIP VIDEO REALI DISPONIBILI:\n{clips_info}\n"
            f"FORMATO SCELTO: {selected_fmt.value}\n"
            f"HINT EXTRA: {custom_angle_hint or 'Nessuno'}\n\n"
            "REGOLE TASSATIVE DI STILE:\n"
            "1. NIENTE elenchi noiosi da manuale ('1. Guardi la temperatura...'). Scrivi come parla davvero un ragazzo/a di 22 anni su TikTok (POV, ironia sottile, curiosità diretta).\n"
            "2. Usa text_style='TIKTOK_CLASSIC_STROKE' (testo bianco bold con contorno nero stile CapCut) e frasi corte (max 8-10 parole).\n"
            "3. Per UGC_SELFIE_HANDHELD_APP imposta visual_type='HANDHELD_APP_PHONE' nelle scene centrali, assegnando una reference_image_path reale della UI così la ragazza mostra e tocca l'iPhone con la vera app sullo schermo.\n"
            "4. Scrivi sia `ugc_prompt` (scatto iPhone 15 raw fotorealistico) sia `motion_prompt` (movimento naturale per Veo 3.1 / Higgsfield).\n"
            "5. Mai scrivere 'link in bio'."
        )
        bp = gemini_client.generate_structured(
            prompt=prompt,
            response_schema=schemas.CampaignBlueprint,
            model=settings.MODEL_REASONING_PRO,
            temperature=0.55,
        )
        bp.campaign_mode = truth_sheet.campaign_mode
        bp.creative_archetype = archetype
        bp.product_id = product["id"]
        bp.recommended_format = recommended_fmt
        bp.format_rationale = rationale
        return bp

    # -----------------------------------------------------------------------
    # Dynamic Multi-Archetype Blueprints (App Promo: GlowRay)
    # -----------------------------------------------------------------------

    def _build_dynamic_app_blueprint(
        self,
        truth_sheet: schemas.ProductTruthSheet,
        archetype: schemas.CreativeArchetype,
        recommended_fmt: schemas.CampaignFormat,
        selected_fmt: schemas.CampaignFormat,
        rationale: str
    ) -> schemas.CampaignBlueprint:
        refs = truth_sheet.reference_image_paths
        clips = truth_sheet.real_video_clip_paths

        def _pick_ref(keyword: str, fallback_idx: int = 0) -> Optional[str]:
            for r in refs:
                if keyword in r.lower():
                    return r
            return refs[fallback_idx % len(refs)] if refs else None

        def _pick_clip(keyword: str) -> Optional[str]:
            for c in clips:
                if keyword in c.lower():
                    return c
            return None

        app_name = truth_sheet.canonical_name

        if archetype == schemas.CreativeArchetype.UGC_SELFIE_HANDHELD_APP and selected_fmt == schemas.CampaignFormat.SHORT_VIDEO:
            # Ragazza vera in spiaggia/terrazza che parla e mostra l'iPhone in mano toccando GlowRay!
            slides = [
                schemas.PlannedSlide(
                    slide_number=1,
                    angle="Selfie iPhone dall'alto sul telo mare, capelli bagnati e occhiali da sole",
                    visual_type="UGC_SCENE",
                    text_headline="pov: hai smesso di tornare dal mare color aragosta",
                    voiceover_script="Ok ma vogliamo parlare di quanto cambia abbronzarsi quando non vai più a caso con gli orari?",
                    duration_sec=3.8,
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt=(
                        "Raw candid iPhone 15 front-camera shot of a naturally tanned 22-year-old Italian woman "
                        "lying on a striped beach towel under bright summer sun, lowering sunglasses slightly, "
                        "wet beach hair, real skin freckles and pores, authentic summer vibe"
                    ),
                    motion_prompt=(
                        "Handheld iPhone selfie video: she lowers her sunglasses slightly, smiles naturally "
                        "and speaks casually to the camera while sunlit waves shimmer softly behind her"
                    ),
                    reference_image_path=_pick_ref("beach_hook", 0),
                    real_video_clip_path=_pick_clip("beach_girl"),
                    product_placement="Hook UGC puro in spiaggia senza mostrare ancora il telefono",
                ),
                schemas.PlannedSlide(
                    slide_number=2,
                    angle="Creator mostra il suo secondo iPhone in mano con Sun Coach di GlowRay attivo e tocca START",
                    visual_type="HANDHELD_APP_PHONE",
                    text_headline="imposto fototipo e UV e mi crea il piano perfetto",
                    voiceover_script="Prima di mettermi al sole apro GlowRay, legge l'UV qui in spiaggia e mi dice i minuti precisi per lato.",
                    duration_sec=4.4,
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt=(
                        "Candid over-the-shoulder / selfie perspective at the beach: a young tanned woman's natural "
                        "right hand holds an iPhone showing the exact Sun Coach UV timer screen from the reference image, "
                        "her thumb about to tap Start Session, sunlit beach towel in soft background"
                    ),
                    motion_prompt=(
                        "Natural handheld camera movement: her thumb taps the Start Session button on the iPhone screen "
                        "while holding the phone steady in bright beach sunlight"
                    ),
                    reference_image_path=_pick_ref("sun_coach", 0),
                    real_video_clip_path=_pick_clip("sun_coach"),
                    product_placement="iPhone tenuto in mano dalla ragazza con schermata reale Sun Coach nitida",
                ),
                schemas.PlannedSlide(
                    slide_number=3,
                    angle="Dettaglio iPhone in mano sul telo mare mentre suona l'avviso FLIP / BACK SIDE",
                    visual_type="HANDHELD_APP_PHONE",
                    text_headline="e suona da sola appena è il momento di girarti",
                    voiceover_script="Così non mi addormento mai da un lato solo: appena suona mi giro e prendo un colore super uniforme.",
                    duration_sec=4.4,
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt=(
                        "Close-up raw iPhone photo on a sunlit beach towel next to sunglasses: a woman's hand picks up "
                        "her iPhone displaying the exact yellow countdown timer Back Side 1 screen from the reference image, "
                        "warm golden afternoon sunlight"
                    ),
                    motion_prompt=(
                        "She picks up the iPhone from the beach towel as the timer screen glows, smiling at the notification; "
                        "authentic handheld iPhone footage"
                    ),
                    reference_image_path=_pick_ref("timer_flip", 0),
                    real_video_clip_path=_pick_clip("timer_flip"),
                    product_placement=f"Chiusura naturale con schermata Timer Flip di {app_name}",
                ),
            ]
            audio_mode = schemas.AudioMode.SPOKEN_ITALIAN_VOICEOVER
        elif archetype == schemas.CreativeArchetype.SOCIAL_COMPETITION_FOMO and selected_fmt == schemas.CampaignFormat.SHORT_VIDEO:
            # Angolo FOMO / Sfida tra amiche (ispirato direttamente a 112.mp4 Community + SunTan Map!)
            slides = [
                schemas.PlannedSlide(
                    slide_number=1,
                    angle="POV relax al sole con occhiali (apertura trend muto con musica)",
                    visual_type="UGC_SCENE",
                    text_headline="volevo stare all'ombra oggi...",
                    duration_sec=3.8,
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Candid vertical iPhone shot of a young woman sunbathing on beach towel with sunglasses",
                    motion_prompt="Subtle handheld iPhone movement as she looks into the lens under summer sun",
                    reference_image_path=_pick_ref("beach_hook", 0),
                    real_video_clip_path=_pick_clip("beach_girl"),
                    product_placement="Hook ironico stile trend TikTok",
                ),
                schemas.PlannedSlide(
                    slide_number=2,
                    angle="Mappa amici SunTan Map e classifica settimanale",
                    visual_type="REAL_APP_CLIP",
                    text_headline="...ma devo battere le mie amiche nella classifica abbronzatura",
                    duration_sec=4.5,
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Close-up iPhone held in hand outdoors showing the SunTan Map with friends pins at the beach",
                    motion_prompt="Thumb scrolling through friends tanning sessions on the map",
                    reference_image_path=_pick_ref("suntan_map", 0),
                    real_video_clip_path=_pick_clip("suntan_map"),
                    product_placement="Schermata reale SunTan Map / Community",
                ),
                schemas.PlannedSlide(
                    slide_number=3,
                    angle="Avvio sessione personalizzata Sun Coach",
                    visual_type="REAL_APP_CLIP",
                    text_headline=f"ti calcola i cicli perfetti senza bruciarti ({app_name} su App Store)",
                    duration_sec=4.6,
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Hand holding iPhone showing Sun Coach UV 8 personalized tanning plan",
                    motion_prompt="Tapping Start Session on the phone screen",
                    reference_image_path=_pick_ref("sun_coach", 0),
                    real_video_clip_path=_pick_clip("sun_coach"),
                    product_placement="Schermata reale Sun Coach",
                ),
            ]
            audio_mode = schemas.AudioMode.SILENT_TRENDING_BEAT
        elif selected_fmt == schemas.CampaignFormat.SHORT_VIDEO:
            # POV_RELATABLE_PROBLEM_TO_DEMO / AESTHETIC_SILENT_TREND (Stile 16 TOP.mp4 & 112.mp4)
            slides = [
                schemas.PlannedSlide(
                    slide_number=1,
                    angle="Hook estetico estivo sul telo mare",
                    visual_type="REAL_APP_CLIP",
                    text_headline="POV: quest'estate niente scottature, solo dorato",
                    duration_sec=4.0,
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Raw iPhone summer beach sunbathing POV golden skin sunlight",
                    motion_prompt="Gentle handheld summer beach POV movement",
                    reference_image_path=_pick_ref("beach_hook", 0),
                    real_video_clip_path=_pick_clip("beach_girl"),
                    product_placement="Hook visivo immediato",
                ),
                schemas.PlannedSlide(
                    slide_number=2,
                    angle="Setup UV e fototipo su GlowRay",
                    visual_type="REAL_APP_CLIP",
                    text_headline="legge l'UV live e divide i minuti fronte/schiena",
                    duration_sec=4.6,
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="iPhone showing Sun Coach UV 8 screen outdoors",
                    motion_prompt="Smooth app interaction starting tanning session",
                    reference_image_path=_pick_ref("sun_coach", 0),
                    real_video_clip_path=_pick_clip("sun_coach"),
                    product_placement="Utilizzo reale Sun Coach",
                ),
                schemas.PlannedSlide(
                    slide_number=3,
                    angle="Countdown attivo con avviso sonoro di rotazione",
                    visual_type="REAL_APP_CLIP",
                    text_headline=f"e ti avvisa a voce quando girarti ({app_name})",
                    duration_sec=4.5,
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="iPhone showing yellow Back Side 1 flip timer ring",
                    motion_prompt="Active timer ticking down on screen",
                    reference_image_path=_pick_ref("timer_flip", 0),
                    real_video_clip_path=_pick_clip("timer_flip"),
                    product_placement="Utilizzo reale Timer Flip",
                ),
            ]
            audio_mode = schemas.AudioMode.SILENT_TRENDING_BEAT
        else:
            # Carosello fotografico 5 slide iPhone autentico (zero badge 1/6, zero finti mockup!)
            slides = [
                schemas.PlannedSlide(
                    slide_number=1,
                    angle="Scatto iPhone estetico al mare",
                    visual_type="UGC_SCENE",
                    text_headline="il motivo per cui torni dal mare rossa invece che abbronzata",
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Raw candid iPhone photo of tanned young woman on beach towel, golden summer sunlight, sunglasses",
                    reference_image_path=_pick_ref("beach_hook", 0),
                    product_placement="Hook estetico senza brand",
                ),
                schemas.PlannedSlide(
                    slide_number=2,
                    angle="iPhone in mano sulla sdraio con schermata UV Sun Coach",
                    visual_type="HANDHELD_APP_PHONE",
                    text_headline="andare a caso con gli orari quando l'UV è a 8 ti brucia in 18 minuti",
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Woman's hand holding iPhone at the beach displaying the exact Sun Coach UV 8 screen from reference",
                    reference_image_path=_pick_ref("sun_coach", 0),
                    product_placement="iPhone in mano con schermata Sun Coach reale",
                ),
                schemas.PlannedSlide(
                    slide_number=3,
                    angle="Dettaglio timer 50/50 fronte e schiena sul telo mare",
                    visual_type="HANDHELD_APP_PHONE",
                    text_headline="da quando uso il timer che suona per girarmi prendo il doppio del colore",
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Close-up iPhone resting on beach towel next to sunscreen showing the exact Back Side 1 timer screen",
                    reference_image_path=_pick_ref("timer_flip", 0),
                    product_placement="Schermata reale Timer Flip",
                ),
                schemas.PlannedSlide(
                    slide_number=4,
                    angle="Mappa amici in spiaggia SunTan Map",
                    visual_type="HANDHELD_APP_PHONE",
                    text_headline="e puoi pure sfidare le tue amiche sulla mappa estiva",
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Hand holding iPhone outdoors showing the exact SunTan Map screen with friend pins",
                    reference_image_path=_pick_ref("suntan_map", 0),
                    product_placement="Schermata reale SunTan Map",
                ),
                schemas.PlannedSlide(
                    slide_number=5,
                    angle="Chiusura con classifica / nome app",
                    visual_type="HANDHELD_APP_PHONE",
                    text_headline=f"l'app si chiama {app_name} sull'App Store",
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Hand holding iPhone in golden hour beach light showing the GlowRay ranking screen",
                    reference_image_path=_pick_ref("community", 0),
                    product_placement="CTA organica pulita",
                ),
            ]
            audio_mode = schemas.AudioMode.SILENT_TRENDING_BEAT

        return schemas.CampaignBlueprint(
            campaign_mode=schemas.CampaignMode.APP_PROMO,
            creative_archetype=archetype,
            audio_mode=audio_mode,
            product_id=truth_sheet.product_id,
            recommended_format=recommended_fmt,
            format_rationale=rationale,
            title_hook=slides[0].text_headline,
            target_audience=truth_sheet.target_persona,
            voice_gender="FEMALE",
            slides=slides,
            suggested_trending_audio="Summer Sunset House / Trending Beach Sound",
            seo_caption=f"Mai più scottature a metà quest'estate ☀️ ({app_name} su App Store)",
            hashtags=["#abbronzatura", "#estate", "#mare", "#glowray", "#perte"],
        )

    # -----------------------------------------------------------------------
    # Dynamic Multi-Archetype Blueprints (TikTok Shop Physical Products)
    # -----------------------------------------------------------------------

    def _build_dynamic_shop_blueprint(
        self,
        product: Dict[str, Any],
        truth_sheet: schemas.ProductTruthSheet,
        archetype: schemas.CreativeArchetype,
        recommended_fmt: schemas.CampaignFormat,
        selected_fmt: schemas.CampaignFormat,
        rationale: str
    ) -> schemas.CampaignBlueprint:
        p_name = truth_sheet.canonical_name
        ref_img = truth_sheet.reference_image_paths[0] if truth_sheet.reference_image_paths else None
        voice = "MALE" if any(k in p_name.lower() for k in ["felpa", "uomo", "boxy", "hoodie"]) else "FEMALE"

        if selected_fmt == schemas.CampaignFormat.SHORT_VIDEO:
            slides = [
                schemas.PlannedSlide(
                    slide_number=1,
                    angle="Selfie specchio camera da letto indossando il capo reale",
                    visual_type="PRODUCT_TRYON",
                    text_headline="quando trovi una felpa boxy pesante che non costa 110€",
                    voiceover_script=f"Ho preso questa {p_name.lower()} dal TikTok Shop per capire se era la solita felpa leggera.",
                    duration_sec=3.8,
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt=(
                        "Raw candid iPhone 15 mirror selfie in a real Italian bedroom with daylight window: "
                        "a 23-year-old athletic person wearing the exact garment from the reference image, natural casual pose"
                    ),
                    motion_prompt="Natural mirror selfie video: stepping slightly back to show how the hoodie drapes on shoulders",
                    reference_image_path=ref_img,
                    product_placement="Virtual Try-On fedele 1:1 allo specchio",
                ),
                schemas.PlannedSlide(
                    slide_number=2,
                    angle="Dettaglio ravvicinato mano che mostra spessore tessuto e cuciture reali",
                    visual_type="PRODUCT_TRYON",
                    text_headline="cotone pesante vero, il cappuccio sta su da solo",
                    voiceover_script="Invece il cotone è pesantissimo, il cappuccio rimane strutturato e non perde pelucchi.",
                    duration_sec=4.0,
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt=(
                        "Close-up handheld iPhone shot in natural window light: a human hand holding the fabric edge "
                        "of the exact garment from the reference image showing heavy fleece thickness and stitching"
                    ),
                    motion_prompt="Hand gently pinching and flexing the thick cotton fabric to demonstrate weight and softness",
                    reference_image_path=ref_img,
                    product_placement="Prova tattile ravvicinata del prodotto reale",
                ),
                schemas.PlannedSlide(
                    slide_number=3,
                    angle="Fit completo allo specchio + indicazione taglia e carrello arancione",
                    visual_type="PRODUCT_TRYON",
                    text_headline="prendi la tua taglia solita (te l'ho lasciata nel carrello qui sotto)",
                    voiceover_script="Prendi pure la tua taglia solita perché veste già morbida. Te la lascio nel carrello arancione qui sotto.",
                    duration_sec=3.8,
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt=(
                        "Full-torso mirror selfie in gym locker room / hallway daylight wearing the exact garment "
                        "from the reference image, relaxed streetwear fit, shot on iPhone"
                    ),
                    motion_prompt="Turning slightly sideways in the mirror to show the boxy cropped waist fit",
                    reference_image_path=ref_img,
                    product_placement="Fit finale + CTA carrello arancione",
                ),
            ]
            audio_mode = schemas.AudioMode.SPOKEN_ITALIAN_VOICEOVER
        else:
            # 5-Slide Organic Photo Mode Carousel (e.g. WEEKLY_ROTATION_SERIES / MIRROR_TRYON_HONEST_FIT)
            is_series = archetype == schemas.CreativeArchetype.WEEKLY_ROTATION_SERIES
            h1 = (
                "la rotazione invernale per andare in palestra senza congelare"
                if is_series
                else "la felpa pesante da 10/10 trovata per caso sul TikTok Shop"
            )
            slides = [
                schemas.PlannedSlide(
                    slide_number=1,
                    angle="Selfie specchio camera luce mattutina",
                    visual_type="PRODUCT_TRYON",
                    text_headline=h1,
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Candid iPhone 15 mirror selfie in bright Italian bedroom wearing the exact garment from reference image",
                    reference_image_path=ref_img,
                    product_placement="Virtual Try-On reale Slide 1",
                ),
                schemas.PlannedSlide(
                    slide_number=2,
                    angle="Fit di spalle e cappuccio in luce naturale",
                    visual_type="PRODUCT_TRYON",
                    text_headline="cade dritta sui fianchi senza fare l'effetto sacco",
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Casual hallway mirror photo shot on iPhone wearing the exact garment from reference image, relaxed fit",
                    reference_image_path=ref_img,
                    product_placement="Mostra taglio sulle spalle",
                ),
                schemas.PlannedSlide(
                    slide_number=3,
                    angle="Primo piano trama cotone e colletto",
                    visual_type="PRODUCT_TRYON",
                    text_headline="interno felpato pesante (zero effetto lucido sintetico)",
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Close-up natural daylight iPhone photo of the exact garment from reference image on wooden bed/hanger",
                    reference_image_path=ref_img,
                    product_placement="Dettaglio materiale fedele 1:1",
                ),
                schemas.PlannedSlide(
                    slide_number=4,
                    angle="Scatto allo specchio in spogliatoio palestra",
                    visual_type="PRODUCT_TRYON",
                    text_headline="lavata 3 volte ed è rimasta identica, prendi la tua taglia abituale",
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Gym locker room mirror selfie shot on iPhone wearing the exact garment from reference image",
                    reference_image_path=ref_img,
                    product_placement="Risoluzione dubbio lavaggio e taglia",
                ),
                schemas.PlannedSlide(
                    slide_number=5,
                    angle="Scatto finale casual con spazio libero per il carrello arancione",
                    visual_type="PRODUCT_TRYON",
                    text_headline="è taggata nel carrello arancione qui sotto finché ci sono le taglie",
                    text_style="TIKTOK_CLASSIC_STROKE",
                    ugc_prompt="Clean natural daylight mirror shot wearing the exact garment from reference image",
                    reference_image_path=ref_img,
                    product_placement="Chiusura conversione carrello arancione",
                ),
            ]
            audio_mode = schemas.AudioMode.SILENT_TRENDING_BEAT

        return schemas.CampaignBlueprint(
            campaign_mode=schemas.CampaignMode.TIKTOK_SHOP,
            creative_archetype=archetype,
            audio_mode=audio_mode,
            product_id=product["id"],
            recommended_format=recommended_fmt,
            format_rationale=rationale,
            title_hook=slides[0].text_headline,
            target_audience=truth_sheet.target_persona,
            voice_gender=voice,
            slides=slides,
            suggested_trending_audio="Trending Streetwear / Gym Lo-Fi Audio",
            seo_caption=f"Finalmente un taglio pesante fatto bene ({p_name}) — trovate taglie e colori nel carrello arancione qui sotto.",
            hashtags=["#tiktokshopitalia", "#streetwearitalia", "#palestra", "#outfitinspo", "#perte"],
        )


content_planner = AutonomousContentPlanner()
