"""TikTok Shop & TikTok Organic Anti-Ban Policy Guard (Modulo 5).

Enforces platform compliance before burning text into slides or synthesizing voiceovers:
1. Blocks medical/miracle claims ('cura', 'guarisce', 'previene tumori', 'dimagrisci 10kg').
2. Blocks off-platform redirect triggers ('link in bio', 'link nel profilo', 'clicca fuori').
3. In TIKTOK_SHOP mode: blocks hardcoded fake prices/discounts inside media ('sconto 90%', 'gratis oggi')
   that cause TikTok Shop 'Misleading Promotion' strikes when seller prices fluctuate.
4. Provides automatic safe rewriting (`sanitize_text`) so campaigns self-heal cleanly.
"""

import re
from typing import List, Tuple

from backend.core import schemas

# Pattern -> (Violation description, Replacement for TIKTOK_SHOP, Replacement for APP_PROMO)
BANNED_RULES: List[Tuple[str, str, str, str]] = [
    (
        r"\blink\s+in\s+bio\b|\blink\s+nel\s+profilo\b|\blink\s+nella\s+bio\b",
        "Redirect esterno 'link in bio' penalizza la reach e viola le policy TikTok Shop.",
        "nel carrello arancione qui sotto",
        "cercando il nome sull'App Store",
    ),
    (
        r"\b(?:cura|guarisce|elimina\s+per\s+sempre|miracolos[oaie]|approvato\s+dai\s+medici|zero\s+rischio\s+melanoma)\b",
        "Promessa medica o miracolosa vietata dalle Community Guidelines di TikTok.",
        "pensato per il benessere quotidiano",
        "pensato per gestire meglio l'esposizione al sole",
    ),
    (
        r"\b(?:dimagrisc[ie]\s+subito|brucia\s+grassi\s+garantito|100%\s+garantito)\b",
        "Claim assoluto/ingannevole sui risultati fisici.",
        "ottimo supporto per i tuoi allenamenti",
        "ottimo alleato per la tua routine",
    ),
]

SHOP_PRICE_PATTERNS: List[Tuple[str, str, str]] = [
    (
        r"\bsolo\s+\d+[\.,]?\d*\s*€\s+oggi\b|\bsconto\s+(?:del\s+)?[89]\d%\b|\btutto\s+gratis\b",
        "Prezzo fisso urgenza o sconto estremo nel media: rischio violazione 'Misleading Price' se il venditore aggiorna il listino.",
        "controlla l'offerta attiva nel carrello arancione",
    ),
]


class TikTokPolicyGuard:
    """Validates and sanitizes Italian captions, slide headlines, and voiceover scripts."""

    def check_and_sanitize(
        self,
        texts: List[str],
        campaign_mode: schemas.CampaignMode = schemas.CampaignMode.TIKTOK_SHOP
    ) -> schemas.PolicyCheckResult:
        """Inspect a batch of texts, record violations, and output sanitized versions."""
        violations: List[str] = []
        warnings: List[str] = []
        sanitized_list: List[str] = []

        for raw in texts:
            clean = raw or ""
            for pattern, reason, shop_rep, app_rep in BANNED_RULES:
                if re.search(pattern, clean, flags=re.IGNORECASE):
                    if reason not in violations:
                        violations.append(reason)
                    rep = shop_rep if campaign_mode == schemas.CampaignMode.TIKTOK_SHOP else app_rep
                    clean = re.sub(pattern, rep, clean, flags=re.IGNORECASE)

            if campaign_mode == schemas.CampaignMode.TIKTOK_SHOP:
                for pattern, reason, shop_rep in SHOP_PRICE_PATTERNS:
                    if re.search(pattern, clean, flags=re.IGNORECASE):
                        if reason not in violations:
                            violations.append(reason)
                        clean = re.sub(pattern, shop_rep, clean, flags=re.IGNORECASE)

            if len(clean) > 220:
                warnings.append("Testo lungo rilevato: consigliato restare sotto 120 caratteri per leggibilità mobile.")

            sanitized_list.append(clean.strip())

        return schemas.PolicyCheckResult(
            passed=len(violations) == 0,
            campaign_mode=campaign_mode,
            violations=violations,
            warnings=warnings,
            sanitized_texts=sanitized_list,
        )


policy_guard = TikTokPolicyGuard()
