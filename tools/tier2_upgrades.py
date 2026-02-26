"""
ARKAINBRAIN — Tier 2 Intelligence Upgrades

UPGRADE 12: PatentIPScannerTool       — Searches Google Patents + USPTO for mechanic IP conflicts
UPGRADE 13: HTML5PrototypeTool        — Generates a playable browser demo from GDD + math model
UPGRADE 14: SoundDesignTool           — AI sound effects via ElevenLabs + full audio design brief
UPGRADE 15: CertificationPlannerTool  — Maps certification path: test lab, standards, timeline, cost
"""

import json
import os
import re
import base64
from datetime import datetime
from pathlib import Path
from typing import Optional

from crewai.tools import BaseTool
from pydantic import BaseModel, Field


# ============================================================
# UPGRADE 12: Patent / IP Scanner
# ============================================================
# Game mechanics can be patented (IGT, Aristocrat, SG hold many).
# This tool searches Google Patents and USPTO to flag potential
# conflicts BEFORE the design is finalized.

class PatentScanInput(BaseModel):
    mechanic_description: str = Field(description="Description of the game mechanic to check, e.g. 'cascading reels where winning symbols are removed and replaced by new symbols falling from above'")
    keywords: list[str] = Field(default_factory=list, description="Specific keywords to search, e.g. ['cascading reels', 'tumbling reels', 'avalanche']")
    theme_name: str = Field(default="", description="Game theme for trademark check, e.g. 'Aztec Gold'")


class PatentIPScannerTool(BaseTool):
    """
    Scans Google Patents + USPTO for potential IP conflicts with proposed
    game mechanics and themes.

    Checks:
    1. PATENTS: Known patented slot mechanics (cascading reels, Megaways, etc.)
    2. TRADEMARKS: Theme name conflicts with existing game titles
    3. KNOWN IP HOLDERS: IGT, Aristocrat, SG Gaming, BTG patent portfolios

    Returns risk assessment with specific patent numbers and recommendations.
    """

    name: str = "patent_ip_scan"
    description: str = (
        "Scan for patent and IP conflicts with proposed game mechanics and themes. "
        "Searches Google Patents, USPTO, and known gaming IP databases. Returns: "
        "patent conflicts (with patent numbers), trademark risks, known IP holders, "
        "and risk mitigation recommendations. Use BEFORE finalizing any novel mechanic."
    )
    args_schema: type[BaseModel] = PatentScanInput

    # Known patented mechanics (hardcoded because these are stable, high-value patents)
    KNOWN_PATENTS = {
        "megaways": {
            "holder": "Big Time Gaming (BTG)",
            "patent_area": "Variable reel modifier mechanic (up to 117,649 ways)",
            "license": "Licensed to select studios. Must license from BTG or risk infringement.",
            "risk": "HIGH — actively enforced",
        },
        "cascading reels": {
            "holder": "Multiple (IGT has early patents, widely licensed now)",
            "patent_area": "Winning symbols removed, replaced by new symbols",
            "license": "Early patents expired/expiring. Lower risk but check specific implementation.",
            "risk": "LOW-MEDIUM — depends on specific implementation",
        },
        "cluster pays": {
            "holder": "NetEnt (original), now widely adopted",
            "patent_area": "Wins based on clusters of adjacent matching symbols",
            "license": "Widely adopted. Original patents likely expired or not enforced.",
            "risk": "LOW",
        },
        "infinity reels": {
            "holder": "ReelPlay / Yggdrasil",
            "patent_area": "Expanding reel set mechanic",
            "license": "Proprietary mechanic. Must license.",
            "risk": "HIGH — proprietary",
        },
        "hold and spin": {
            "holder": "Aristocrat (Lightning Link family)",
            "patent_area": "Locked symbols with respins until no new symbols land",
            "license": "Aristocrat aggressively enforces. Many variations exist in gray area.",
            "risk": "MEDIUM — depends on implementation specifics",
        },
        "bonus buy": {
            "holder": "No single holder (mechanic is generic)",
            "patent_area": "Pay multiplied bet to trigger bonus directly",
            "license": "No IP issue. Note: BANNED in UK, Sweden, Spain.",
            "risk": "LOW (IP) but HIGH (regulatory in some markets)",
        },
        "mystery symbols": {
            "holder": "No single holder",
            "patent_area": "Symbols that reveal as matching symbol on each spin",
            "license": "Generic mechanic, widely used.",
            "risk": "LOW",
        },
        "split symbols": {
            "holder": "Various studios have implementations",
            "patent_area": "Symbols that split into multiple instances",
            "license": "Check specific implementation against iSoftBet, Thunderkick patents.",
            "risk": "LOW-MEDIUM",
        },
        "walking wilds": {
            "holder": "NetEnt (Gonzo's Quest era), widely adopted",
            "patent_area": "Wild symbols that move across reels each spin",
            "license": "Widely adopted. Low enforcement risk.",
            "risk": "LOW",
        },
        "link and win": {
            "holder": "Microgaming / Various",
            "patent_area": "Connected jackpot mechanic across games",
            "license": "Multiple implementations exist. Check specific variant.",
            "risk": "MEDIUM",
        },
    }

    def _run(self, mechanic_description: str, keywords: list[str] = None, theme_name: str = "") -> str:
        serper_key = os.getenv("SERPER_API_KEY")
        keywords = keywords or []

        results = {
            "mechanic_description": mechanic_description,
            "theme_name": theme_name,
            "known_patent_hits": [],
            "patent_search_results": [],
            "trademark_results": [],
            "risk_assessment": {},
            "recommendations": [],
        }

        # Phase 1: Check against known patents
        desc_lower = mechanic_description.lower()
        all_keywords = set(k.lower() for k in keywords)
        all_keywords.update(desc_lower.split())

        for mechanic, info in self.KNOWN_PATENTS.items():
            if mechanic in desc_lower or any(kw in mechanic for kw in all_keywords):
                results["known_patent_hits"].append({
                    "mechanic": mechanic,
                    **info,
                })

        # Phase 2: Search Google Patents via Serper
        if serper_key:
            import httpx
            search_terms = keywords[:3] if keywords else mechanic_description.split()[:5]

            patent_queries = [
                f"slot machine {' '.join(search_terms)} patent gaming",
                f"gaming device {' '.join(search_terms[:3])} patent US",
            ]

            for q in patent_queries:
                try:
                    resp = httpx.post(
                        "https://google.serper.dev/search",
                        headers={"X-API-KEY": serper_key, "Content-Type": "application/json"},
                        json={"q": q + " site:patents.google.com", "num": 5},
                        timeout=15.0,
                    )
                    for item in resp.json().get("organic", [])[:5]:
                        results["patent_search_results"].append({
                            "title": item.get("title", ""),
                            "snippet": item.get("snippet", ""),
                            "url": item.get("link", ""),
                        })
                except Exception:
                    continue

            # Phase 3: Trademark search for theme name
            if theme_name:
                try:
                    # Search for existing games with similar names
                    resp = httpx.post(
                        "https://google.serper.dev/search",
                        headers={"X-API-KEY": serper_key, "Content-Type": "application/json"},
                        json={"q": f'"{theme_name}" slot game', "num": 8},
                        timeout=15.0,
                    )
                    for item in resp.json().get("organic", [])[:6]:
                        results["trademark_results"].append({
                            "title": item.get("title", ""),
                            "snippet": item.get("snippet", ""),
                            "url": item.get("link", ""),
                        })

                    # Check USPTO
                    resp2 = httpx.post(
                        "https://google.serper.dev/search",
                        headers={"X-API-KEY": serper_key, "Content-Type": "application/json"},
                        json={"q": f'"{theme_name}" trademark gaming site:tsdr.uspto.gov OR site:tmsearch.uspto.gov', "num": 3},
                        timeout=15.0,
                    )
                    for item in resp2.json().get("organic", [])[:3]:
                        results["trademark_results"].append({
                            "source": "USPTO",
                            "title": item.get("title", ""),
                            "url": item.get("link", ""),
                        })
                except Exception:
                    pass

        # Phase 4: Risk assessment
        high_risks = [h for h in results["known_patent_hits"] if h["risk"].startswith("HIGH")]
        med_risks = [h for h in results["known_patent_hits"] if "MEDIUM" in h["risk"]]
        trademark_hits = len(results["trademark_results"])

        overall_risk = "LOW"
        if high_risks:
            overall_risk = "HIGH"
        elif med_risks or trademark_hits > 3:
            overall_risk = "MEDIUM"

        results["risk_assessment"] = {
            "overall_ip_risk": overall_risk,
            "patent_conflicts": len(high_risks),
            "patent_warnings": len(med_risks),
            "trademark_similar_names": trademark_hits,
        }

        # Recommendations
        if high_risks:
            for h in high_risks:
                results["recommendations"].append(
                    f"HIGH RISK: '{h['mechanic']}' is patented by {h['holder']}. {h['license']} "
                    f"Either license the mechanic or design a distinct alternative."
                )
        if trademark_hits > 3:
            results["recommendations"].append(
                f"Theme name '{theme_name}' has {trademark_hits} existing games with similar names. "
                f"Consider a more distinctive title to avoid confusion."
            )
        if not results["recommendations"]:
            results["recommendations"].append("No significant IP conflicts detected. Proceed with caution — this scan is not legal advice.")

        return json.dumps(results, indent=2)


# ============================================================
# UPGRADE 13: HTML5 Prototype Generator
# ============================================================
# Generates a single-file playable browser demo from the GDD + math.
# Output: standalone .html file with embedded JS/CSS.

class PrototypeInput(BaseModel):
    game_title: str = Field(description="Game title")
    theme: str = Field(description="Game theme, e.g. 'Ancient Egyptian'")
    grid_cols: int = Field(default=5, description="Number of columns")
    grid_rows: int = Field(default=3, description="Number of rows")
    symbols: list[str] = Field(default_factory=list, description="Symbol names, e.g. ['pharaoh', 'scarab', 'ankh', 'eye', 'A', 'K', 'Q', 'J']")
    paytable_summary: str = Field(default="", description="Paytable summary for the pay screen")
    features: list[str] = Field(default_factory=list, description="Feature names, e.g. ['Free Spins', 'Expanding Wilds']")
    color_primary: str = Field(default="#1a1a2e", description="Primary background color hex")
    color_accent: str = Field(default="#e6b800", description="Accent color hex (gold, etc)")
    color_text: str = Field(default="#ffffff", description="Text color hex")
    target_rtp: float = Field(default=96.0, description="Target RTP for the demo")
    output_dir: str = Field(default="./output", description="Where to save the HTML file")


class HTML5PrototypeTool(BaseTool):
    """
    Generates a playable single-file HTML5 slot demo.

    The demo includes:
    - Animated spinning reels with symbol display
    - Spin button, bet adjustment, balance tracking
    - Win detection and celebration animations
    - Paytable screen
    - Mobile-responsive layout
    - Configurable theme colors and symbols

    Output: standalone .html file (no dependencies, offline-capable)
    """

    name: str = "generate_prototype"
    description: str = (
        "Generate a playable HTML5 slot game prototype. Single-file, no dependencies. "
        "Includes animated reels, spin button, win detection, paytable, and mobile layout. "
        "Use AFTER the GDD and math model are complete to create a shareable demo. "
        "Output: standalone .html file that runs in any browser."
    )
    args_schema: type[BaseModel] = PrototypeInput

    def _run(self, game_title: str, theme: str, grid_cols: int = 5, grid_rows: int = 3,
             symbols: list[str] = None, paytable_summary: str = "", features: list[str] = None,
             color_primary: str = "#1a1a2e", color_accent: str = "#e6b800",
             color_text: str = "#ffffff", target_rtp: float = 96.0,
             output_dir: str = "./output") -> str:

        symbols = symbols or ["👑", "💎", "🏆", "🌟", "A", "K", "Q", "J", "10"]
        features = features or ["Free Spins"]

        # Build the symbol definitions for JS
        # High-pay symbols (first 4), low-pay (rest)
        high_pay = symbols[:4] if len(symbols) >= 4 else symbols
        low_pay = symbols[4:] if len(symbols) > 4 else ["A", "K", "Q", "J"]
        all_syms = high_pay + low_pay

        # Build weighted reel strip to approximate target RTP
        # More low-pay = lower RTP; more high-pay = higher RTP
        reel_weights = []
        for s in all_syms:
            if s in high_pay:
                reel_weights.append(f'{{sym: "{s}", weight: 2}}')
            else:
                reel_weights.append(f'{{sym: "{s}", weight: 5}}')

        reel_js = ",\n            ".join(reel_weights)

        # Build paytable HTML
        pay_rows = ""
        for i, s in enumerate(high_pay):
            multiplier = (10 - i * 2) if i < len(high_pay) else 2
            pay_rows += f'<tr><td class="sym-cell">{s}</td><td>×5={multiplier*5}</td><td>×4={multiplier*3}</td><td>×3={multiplier}</td></tr>\n'
        for i, s in enumerate(low_pay):
            multiplier = max(1, 3 - i)
            pay_rows += f'<tr><td class="sym-cell">{s}</td><td>×5={multiplier*3}</td><td>×4={multiplier*2}</td><td>×3={multiplier}</td></tr>\n'

        features_html = "".join(f"<li>{f}</li>" for f in features)

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no">
<title>{game_title} — Prototype</title>
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ font-family: 'Segoe UI', Tahoma, sans-serif; background: {color_primary}; color: {color_text}; min-height: 100vh; display: flex; flex-direction: column; align-items: center; overflow-x: hidden; }}
.header {{ padding: 16px; text-align: center; }}
.header h1 {{ font-size: 24px; color: {color_accent}; text-shadow: 0 0 20px {color_accent}44; letter-spacing: 1px; }}
.header .tag {{ font-size: 11px; opacity: 0.5; margin-top: 4px; }}
.reel-window {{ display: grid; grid-template-columns: repeat({grid_cols}, 1fr); gap: 4px; padding: 8px; background: #000; border-radius: 12px; border: 2px solid {color_accent}44; box-shadow: 0 0 40px {color_accent}15; margin: 8px; max-width: 500px; width: 90vw; }}
.cell {{ width: 100%; aspect-ratio: 1; display: grid; place-items: center; background: {color_primary}; border-radius: 6px; font-size: clamp(20px, 6vw, 36px); transition: all 0.15s; position: relative; overflow: hidden; }}
.cell.spinning {{ animation: blur-spin 0.1s linear infinite; }}
@keyframes blur-spin {{ 0% {{ opacity: 1; transform: translateY(0); }} 50% {{ opacity: 0.3; transform: translateY(-8px); }} 100% {{ opacity: 1; transform: translateY(0); }} }}
.cell.win {{ background: {color_accent}22; box-shadow: inset 0 0 20px {color_accent}44; animation: glow-pulse 0.5s ease 3; }}
@keyframes glow-pulse {{ 0%,100% {{ box-shadow: inset 0 0 20px {color_accent}44; }} 50% {{ box-shadow: inset 0 0 40px {color_accent}88; }} }}
.hud {{ display: flex; justify-content: space-between; align-items: center; padding: 12px 20px; max-width: 500px; width: 90vw; font-size: 13px; }}
.hud-item {{ text-align: center; }}
.hud-item .label {{ font-size: 10px; opacity: 0.5; text-transform: uppercase; }}
.hud-item .value {{ font-size: 18px; font-weight: 700; color: {color_accent}; }}
.win-display {{ height: 40px; display: grid; place-items: center; font-size: 22px; font-weight: 800; color: {color_accent}; text-shadow: 0 0 15px {color_accent}; opacity: 0; transition: opacity 0.3s; }}
.win-display.show {{ opacity: 1; animation: win-pop 0.4s ease; }}
@keyframes win-pop {{ 0% {{ transform: scale(0.5); }} 60% {{ transform: scale(1.2); }} 100% {{ transform: scale(1); }} }}
.controls {{ display: flex; gap: 12px; align-items: center; margin: 12px 0; }}
.btn {{ padding: 14px 40px; border-radius: 50px; border: none; font-size: 16px; font-weight: 700; cursor: pointer; transition: all 0.2s; }}
.btn-spin {{ background: linear-gradient(135deg, {color_accent}, {color_accent}cc); color: #000; box-shadow: 0 0 25px {color_accent}33; }}
.btn-spin:hover {{ transform: scale(1.05); box-shadow: 0 0 35px {color_accent}55; }}
.btn-spin:disabled {{ opacity: 0.4; transform: none; cursor: not-allowed; }}
.btn-sm {{ padding: 8px 16px; font-size: 13px; background: #ffffff15; color: {color_text}; border: 1px solid #ffffff22; border-radius: 8px; }}
.btn-sm:hover {{ background: #ffffff25; }}
.paytable {{ display: none; position: fixed; inset: 0; z-index: 100; background: {color_primary}ee; padding: 40px 20px; overflow-y: auto; }}
.paytable.show {{ display: block; }}
.paytable h2 {{ color: {color_accent}; margin-bottom: 16px; text-align: center; }}
.paytable table {{ width: 100%; max-width: 400px; margin: 0 auto; border-collapse: collapse; font-size: 14px; }}
.paytable td {{ padding: 8px 12px; border-bottom: 1px solid #ffffff15; text-align: center; }}
.paytable .sym-cell {{ font-size: 24px; }}
.paytable .close {{ position: absolute; top: 16px; right: 16px; font-size: 24px; cursor: pointer; opacity: 0.5; }}
.paytable .close:hover {{ opacity: 1; }}
.features {{ max-width: 400px; margin: 16px auto; padding: 16px; background: #ffffff08; border-radius: 8px; }}
.features h3 {{ color: {color_accent}; font-size: 14px; margin-bottom: 8px; }}
.features li {{ font-size: 12px; opacity: 0.7; margin-left: 16px; margin-bottom: 4px; }}
.footer {{ margin-top: auto; padding: 12px; text-align: center; font-size: 10px; opacity: 0.3; }}
.prototype-badge {{ position: fixed; top: 8px; right: 8px; padding: 4px 10px; background: #ff000088; color: #fff; font-size: 10px; font-weight: 700; border-radius: 4px; z-index: 200; text-transform: uppercase; }}
</style>
</head>
<body>
<div class="prototype-badge">PROTOTYPE — NOT FOR PRODUCTION</div>
<div class="header">
    <h1>{game_title}</h1>
    <div class="tag">{theme} • {grid_cols}×{grid_rows} • Target RTP {target_rtp}%</div>
</div>
<div class="win-display" id="winDisplay"></div>
<div class="reel-window" id="reelWindow"></div>
<div class="hud">
    <div class="hud-item"><div class="label">Balance</div><div class="value" id="balance">1000.00</div></div>
    <div class="hud-item"><div class="label">Bet</div><div class="value" id="betDisplay">1.00</div></div>
    <div class="hud-item"><div class="label">Total Won</div><div class="value" id="totalWon">0.00</div></div>
</div>
<div class="controls">
    <button class="btn btn-sm" onclick="adjustBet(-0.25)">−</button>
    <button class="btn btn-spin" id="spinBtn" onclick="spin()">SPIN</button>
    <button class="btn btn-sm" onclick="adjustBet(0.25)">+</button>
    <button class="btn btn-sm" onclick="togglePaytable()">PAY</button>
</div>
<div class="footer">ARKAINBRAIN Prototype • {game_title} • For evaluation only</div>
<div class="paytable" id="paytable">
    <span class="close" onclick="togglePaytable()">✕</span>
    <h2>{game_title} — Paytable</h2>
    <table>
        <tr style="opacity:0.5"><td></td><td>×5</td><td>×4</td><td>×3</td></tr>
        {pay_rows}
    </table>
    <div class="features"><h3>Features</h3><ul>{features_html}</ul></div>
    <p style="text-align:center;font-size:11px;opacity:0.4;margin-top:16px">{paytable_summary}</p>
</div>
<script>
const COLS = {grid_cols}, ROWS = {grid_rows};
const SYMBOLS = [{reel_js}];
const TOTAL_WEIGHT = SYMBOLS.reduce((s, x) => s + x.weight, 0);

let balance = 1000, bet = 1, totalWon = 0, spinning = false;
const grid = [];
const reelWindow = document.getElementById('reelWindow');

// Build grid
for (let r = 0; r < ROWS; r++) {{
    grid[r] = [];
    for (let c = 0; c < COLS; c++) {{
        const cell = document.createElement('div');
        cell.className = 'cell';
        cell.id = `cell_${{r}}_${{c}}`;
        reelWindow.appendChild(cell);
        grid[r][c] = cell;
    }}
}}

function weightedRandom() {{
    let r = Math.random() * TOTAL_WEIGHT, acc = 0;
    for (const s of SYMBOLS) {{ acc += s.weight; if (r < acc) return s.sym; }}
    return SYMBOLS[SYMBOLS.length-1].sym;
}}

function adjustBet(d) {{ bet = Math.max(0.25, Math.min(25, +(bet + d).toFixed(2))); document.getElementById('betDisplay').textContent = bet.toFixed(2); }}
function togglePaytable() {{ document.getElementById('paytable').classList.toggle('show'); }}

async function spin() {{
    if (spinning || balance < bet) return;
    spinning = true;
    balance -= bet;
    updateHUD();
    document.getElementById('spinBtn').disabled = true;
    document.getElementById('winDisplay').className = 'win-display';
    document.getElementById('winDisplay').textContent = '';

    // Clear win highlights
    for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) grid[r][c].classList.remove('win');

    // Spin animation — staggered columns
    for (let c = 0; c < COLS; c++) for (let r = 0; r < ROWS; r++) grid[r][c].classList.add('spinning');

    const result = [];
    for (let r = 0; r < ROWS; r++) {{ result[r] = []; for (let c = 0; c < COLS; c++) result[r][c] = weightedRandom(); }}

    // Stop columns one by one
    for (let c = 0; c < COLS; c++) {{
        await new Promise(res => setTimeout(res, 200 + c * 150));
        for (let r = 0; r < ROWS; r++) {{
            grid[r][c].classList.remove('spinning');
            grid[r][c].textContent = result[r][c];
        }}
    }}

    // Check wins (left-to-right consecutive)
    let totalPay = 0;
    for (let r = 0; r < ROWS; r++) {{
        let count = 1;
        for (let c = 1; c < COLS; c++) {{
            if (result[r][c] === result[r][0]) count++; else break;
        }}
        if (count >= 3) {{
            const symIdx = SYMBOLS.findIndex(s => s.sym === result[r][0]);
            const isHigh = symIdx < {len(high_pay)};
            const basePay = isHigh ? (10 - symIdx * 2) : Math.max(1, 3 - (symIdx - {len(high_pay)}));
            const multiplier = count === 5 ? 5 : count === 4 ? 3 : 1;
            totalPay += basePay * multiplier * bet;
            for (let c = 0; c < count; c++) grid[r][c].classList.add('win');
        }}
    }}

    if (totalPay > 0) {{
        balance += totalPay;
        totalWon += totalPay;
        const wd = document.getElementById('winDisplay');
        wd.textContent = `WIN ${{totalPay.toFixed(2)}}`;
        wd.className = 'win-display show';
    }}

    updateHUD();
    spinning = false;
    document.getElementById('spinBtn').disabled = false;
}}

function updateHUD() {{
    document.getElementById('balance').textContent = balance.toFixed(2);
    document.getElementById('totalWon').textContent = totalWon.toFixed(2);
}}

// Initial random fill
for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) grid[r][c].textContent = weightedRandom();
</script>
</body>
</html>"""

        # Save
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r'[^a-z0-9]+', '_', game_title.lower())[:30]
        file_path = out_path / f"{slug}_prototype.html"
        file_path.write_text(html, encoding="utf-8")

        return json.dumps({
            "status": "success",
            "file_path": str(file_path),
            "file_size_kb": round(file_path.stat().st_size / 1024, 1),
            "grid": f"{grid_cols}x{grid_rows}",
            "symbols": len(all_syms),
            "features": features,
            "note": "Standalone HTML5 file — open in any browser. Marked as PROTOTYPE.",
        }, indent=2)


# ============================================================
# UPGRADE 14: Sound Design — ElevenLabs AI Audio
# ============================================================
# Two-layer tool:
# A) Writes a comprehensive audio design document
# B) Generates actual .mp3 sound effects via ElevenLabs Sound Effects API

class SoundDesignInput(BaseModel):
    action: str = Field(description="'generate_brief' for audio design doc, 'generate_sfx' for AI sound effects, 'full' for both")
    theme: str = Field(default="", description="Game theme, e.g. 'Ancient Egyptian'")
    sound_type: str = Field(default="", description="For generate_sfx: 'spin_start', 'spin_stop', 'win_small', 'win_big', 'win_mega', 'scatter_land', 'bonus_trigger', 'free_spin_start', 'ambient', 'reel_tick', 'button_click', 'anticipation'")
    description: str = Field(default="", description="For generate_sfx: detailed description of the sound, e.g. 'mystical Egyptian wind chime with reverb'")
    duration: float = Field(default=2.0, description="For generate_sfx: duration in seconds (0.5-10)")
    output_dir: str = Field(default="./output/audio", description="Save directory")
    gdd_context: str = Field(default="", description="For generate_brief: GDD context for themed audio design")


class SoundDesignTool(BaseTool):
    """
    AI-powered sound design for slot games.

    Two modes:
    - 'generate_brief': Creates a comprehensive audio design document with
      all required sounds, reference descriptions, and emotional targets.
    - 'generate_sfx': Generates actual sound effects via ElevenLabs Sound Effects API.
    - 'full': Brief + generates all core sounds.

    The brief covers: ambient loops, spin mechanics (start/stop/tick), win tiers
    (small/medium/big/mega), feature triggers, bonus music, anticipation builds,
    UI sounds, and adaptive audio specs.
    """

    name: str = "sound_design"
    description: str = (
        "Create game audio: generate a detailed audio design brief and/or produce actual "
        "AI-generated sound effects via ElevenLabs. Use 'generate_brief' for the full audio "
        "design document. Use 'generate_sfx' to create a specific sound effect. Use 'full' "
        "to create the brief AND generate all core sounds. Requires ELEVENLABS_API_KEY for "
        "sound generation."
    )
    args_schema: type[BaseModel] = SoundDesignInput

    # Core sounds every slot needs
    CORE_SOUNDS = {
        "spin_start": "Short mechanical whoosh, reels beginning to spin, slight metallic click",
        "reel_tick": "Subtle tick as each symbol passes, rhythmic, satisfying",
        "spin_stop": "Reels stopping one by one, solid thunk, decreasing tempo",
        "win_small": "Brief cheerful chime, coins clinking, subtle and quick",
        "win_medium": "Ascending musical phrase, brighter chimes, moderate celebration",
        "win_big": "Dramatic fanfare, orchestral hit, coin cascade, excitement building",
        "win_mega": "Epic orchestral climax, massive coin shower, crowd cheering, triumphant horns",
        "scatter_land": "Mysterious resonant gong, magical shimmer, anticipation trigger",
        "bonus_trigger": "Explosive dramatic transition, cinematic impact, energy building to excitement",
        "free_spin_start": "Ethereal magical transition, atmosphere shift, new world opening",
        "anticipation": "Tension building drone, heartbeat rhythm, increasing intensity",
        "button_click": "Clean tactile click, satisfying haptic feedback",
        "ambient": "Theme-appropriate background atmosphere, subtle and loopable",
    }

    def _run(self, action: str, theme: str = "", sound_type: str = "", description: str = "",
             duration: float = 2.0, output_dir: str = "./output/audio",
             gdd_context: str = "") -> str:

        if action == "generate_brief":
            return self._generate_brief(theme, gdd_context, output_dir)
        elif action == "generate_sfx":
            return self._generate_sfx(theme, sound_type, description, duration, output_dir)
        elif action == "full":
            return self._generate_full(theme, gdd_context, output_dir)
        else:
            return json.dumps({"error": f"Unknown action: {action}. Use 'generate_brief', 'generate_sfx', or 'full'."})

    def _generate_brief(self, theme: str, gdd_context: str, output_dir: str) -> str:
        """Generate a comprehensive audio design document."""
        # Theme-specific audio direction
        theme_audio = self._get_theme_audio_profile(theme)

        brief = f"""# Audio Design Brief — {theme or 'Untitled Game'}
Generated by ARKAINBRAIN Sound Design Engine
Date: {datetime.now().strftime('%Y-%m-%d')}

## Audio Direction
**Theme:** {theme}
**Mood:** {theme_audio['mood']}
**Instruments:** {', '.join(theme_audio['instruments'])}
**Key Signature:** {theme_audio['key']}
**Tempo Range:** {theme_audio['tempo']}

## Core Sound Effects

### Spin Mechanics
| Sound | Duration | Description | Emotional Target |
|-------|----------|-------------|-----------------|
| Spin Start | 0.5s | {theme_audio['theme_prefix']} whoosh with mechanical undertone | Anticipation, energy |
| Reel Tick | 0.1s | Rhythmic tick per symbol, {theme_audio['theme_prefix']} character | Satisfaction, rhythm |
| Spin Stop (per reel) | 0.3s | Solid thunk with {theme_audio['theme_prefix']} resonance, pitched down for each subsequent reel | Resolution, weight |

### Win Tiers
| Tier | Duration | Description | Emotional Target |
|------|----------|-------------|-----------------|
| Small Win (3-10x) | 1.5s | {theme_audio['win_small']} | Pleasant surprise |
| Medium Win (10-50x) | 2.5s | {theme_audio['win_medium']} | Growing excitement |
| Big Win (50-500x) | 4.0s | {theme_audio['win_big']} | Triumph, euphoria |
| Mega Win (500x+) | 8.0s | {theme_audio['win_mega']} | Peak experience, awe |

### Feature Sounds
| Sound | Duration | Description | Emotional Target |
|-------|----------|-------------|-----------------|
| Scatter Land | 1.0s | {theme_audio['scatter']} | Anticipation spike |
| Bonus Trigger | 2.0s | {theme_audio['bonus_trigger']} | Maximum excitement |
| Free Spin Start | 2.0s | {theme_audio['free_spin']} | World transition |
| Anticipation Build | 3-6s | {theme_audio['anticipation']} | Tension, suspense |

### UI Sounds
| Sound | Duration | Description |
|-------|----------|-------------|
| Button Click | 0.1s | Clean {theme_audio['theme_prefix']} tactile click |
| Menu Open/Close | 0.3s | Subtle swoosh with {theme_audio['theme_prefix']} character |
| Bet Change | 0.15s | Pitched coin click, higher pitch = higher bet |
| Autoplay Toggle | 0.2s | Mechanical switch with confirmation tone |

### Ambient / Music
| Layer | Description | Loop Length |
|-------|-------------|-------------|
| Base Game Ambient | {theme_audio['ambient']} | 60-120s seamless loop |
| Feature Ambient | {theme_audio['feature_ambient']} | 30-60s seamless loop |
| Anticipation Underscore | Building tension drone | 10s, layerable |

## Adaptive Audio Specs
- **Win tier crossfade:** 0.5s between tiers, pitch-matched
- **Near-miss:** Subtle tension resolution (minor chord down) after near-win
- **Dry streak relief:** After 20+ no-win spins, slight ambient variation to maintain engagement
- **Mobile considerations:** All SFX audible without headphones at 50% volume
- **Compression:** -14 LUFS target for mobile, -16 LUFS for desktop

## Technical Requirements
- Format: MP3 320kbps + WAV 44.1kHz/16-bit
- Naming: {{game_slug}}_{{sound_type}}_v1.mp3
- Deliver: Separate stems for each layer
- Looping: Ambient must loop seamlessly (crossfade points marked)

{f"## GDD Context" + chr(10) + gdd_context[:2000] if gdd_context else ""}
"""

        Path(output_dir).mkdir(parents=True, exist_ok=True)
        brief_path = Path(output_dir) / "audio_design_brief.md"
        brief_path.write_text(brief, encoding="utf-8")

        return json.dumps({
            "status": "success",
            "file_path": str(brief_path),
            "sounds_specified": len(self.CORE_SOUNDS),
            "theme_profile": theme_audio["mood"],
        }, indent=2)

    def _generate_sfx(self, theme: str, sound_type: str, description: str, duration: float, output_dir: str) -> str:
        """Generate a sound effect using ElevenLabs."""
        api_key = os.getenv("ELEVENLABS_API_KEY")
        if not api_key:
            return json.dumps({
                "status": "skipped",
                "reason": "ELEVENLABS_API_KEY not set. Add it to .env to enable AI sound generation.",
                "sound_type": sound_type,
                "description": description,
            })

        try:
            import httpx

            # Build the prompt
            theme_audio = self._get_theme_audio_profile(theme)
            if not description:
                description = self.CORE_SOUNDS.get(sound_type, f"{theme_audio['theme_prefix']} game sound effect")

            full_prompt = f"{theme_audio['theme_prefix']} slot game {sound_type}: {description}"

            # Clamp duration
            duration = max(0.5, min(22.0, duration))

            response = httpx.post(
                "https://api.elevenlabs.io/v1/sound-generation",
                headers={
                    "xi-api-key": api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "text": full_prompt,
                    "duration_seconds": duration,
                    "prompt_influence": 0.5,
                },
                timeout=30.0,
            )

            if response.status_code == 200:
                Path(output_dir).mkdir(parents=True, exist_ok=True)
                file_name = f"{sound_type or 'sfx'}_{re.sub(r'[^a-z0-9]+', '_', theme.lower())[:20]}.mp3"
                file_path = Path(output_dir) / file_name
                file_path.write_bytes(response.content)

                return json.dumps({
                    "status": "success",
                    "file_path": str(file_path),
                    "sound_type": sound_type,
                    "duration_seconds": duration,
                    "prompt": full_prompt,
                    "file_size_kb": round(file_path.stat().st_size / 1024, 1),
                }, indent=2)
            else:
                error_detail = ""
                try:
                    error_detail = response.json().get("detail", {}).get("message", response.text[:200])
                except Exception:
                    error_detail = response.text[:200]
                return json.dumps({
                    "status": "error",
                    "http_status": response.status_code,
                    "error": error_detail,
                    "sound_type": sound_type,
                })

        except Exception as e:
            return json.dumps({"status": "error", "error": str(e), "sound_type": sound_type})

    def _generate_full(self, theme: str, gdd_context: str, output_dir: str) -> str:
        """Generate brief + all core sound effects."""
        results = {"brief": None, "sounds": []}

        # Generate brief
        brief_result = json.loads(self._generate_brief(theme, gdd_context, output_dir))
        results["brief"] = brief_result

        # Generate each core sound
        theme_audio = self._get_theme_audio_profile(theme)
        durations = {
            "spin_start": 0.5, "reel_tick": 0.2, "spin_stop": 0.5,
            "win_small": 1.5, "win_medium": 2.5, "win_big": 4.0, "win_mega": 8.0,
            "scatter_land": 1.0, "bonus_trigger": 2.5, "free_spin_start": 2.0,
            "anticipation": 5.0, "button_click": 0.2, "ambient": 10.0,
        }

        for sound_type, default_desc in self.CORE_SOUNDS.items():
            dur = durations.get(sound_type, 2.0)
            sfx_result = json.loads(self._generate_sfx(theme, sound_type, default_desc, dur, output_dir))
            results["sounds"].append(sfx_result)

        success_count = sum(1 for s in results["sounds"] if s.get("status") == "success")
        return json.dumps({
            "status": "complete",
            "brief": brief_result.get("file_path", ""),
            "sounds_generated": success_count,
            "sounds_total": len(self.CORE_SOUNDS),
            "sounds": results["sounds"],
        }, indent=2)

    def _get_theme_audio_profile(self, theme: str) -> dict:
        """Return theme-specific audio direction."""
        theme_lower = theme.lower() if theme else ""
        profiles = {
            "egypt": {
                "mood": "Mystical, ancient, mysterious with golden opulence",
                "instruments": ["oud", "darbuka", "ney flute", "orchestral strings", "metal chimes"],
                "key": "D minor / Bb major", "tempo": "85-110 BPM",
                "theme_prefix": "Ancient Egyptian mystical",
                "win_small": "Golden coin chimes with soft oud melody",
                "win_medium": "Ascending darbuka rhythm with orchestral strings building",
                "win_big": "Full orchestral pharaoh fanfare with massive percussion and choral voices",
                "win_mega": "Epic cinematic pyramid revelation — thunderous drums, choral climax, gold cascade",
                "scatter": "Deep mystical gong with sand-like shimmer and whispered ancient chant",
                "bonus_trigger": "Tomb door grinding open with dramatic orchestral sting and energy burst",
                "free_spin": "Ethereal dimension shift — swirling sand, mystical portal opening",
                "anticipation": "Low darbuka heartbeat building with ney flute tension",
                "ambient": "Desert wind with distant oud melody, subtle golden chimes, temple atmosphere",
                "feature_ambient": "Inside the pyramid — reverberant, mystical, torch crackling, deeper instruments",
            },
            "norse": {
                "mood": "Epic, powerful, mythological with northern coldness",
                "instruments": ["war drums", "hurdy-gurdy", "Nordic fiddle", "brass horns", "choral voices"],
                "key": "E minor / C minor", "tempo": "90-120 BPM",
                "theme_prefix": "Viking Norse epic",
                "win_small": "Shield clang with brief horn note",
                "win_medium": "Rising war drum rhythm with Nordic fiddle melody",
                "win_big": "Full Viking battle fanfare — massive drums, brass, choral warriors",
                "win_mega": "Ragnarok-level epic — thunder, choral crescendo, legendary horn call",
                "scatter": "Thor's hammer strike with electrical crackle and deep resonance",
                "bonus_trigger": "Bifrost bridge activation — massive energy build, dimensional shift",
                "free_spin": "Valhalla gates opening — ethereal choral transition, golden light",
                "anticipation": "War drums building tempo, breath of icy wind",
                "ambient": "Northern wind, distant war drums, ravens calling, crackling fire",
                "feature_ambient": "Valhalla hall — grand reverb, feasting sounds, heroic undertone",
            },
        }

        # Match theme to profile
        for key, profile in profiles.items():
            if key in theme_lower:
                return profile

        # Default profile
        return {
            "mood": "Dynamic, exciting, premium casino atmosphere",
            "instruments": ["orchestral ensemble", "electronic synths", "percussion", "piano"],
            "key": "C major / A minor", "tempo": "100-120 BPM",
            "theme_prefix": f"{theme} themed" if theme else "Casino",
            "win_small": "Bright chime cascade with subtle celebration",
            "win_medium": "Ascending orchestral phrase with growing energy",
            "win_big": "Full orchestral triumph with percussion crescendo and coin shower",
            "win_mega": "Epic cinematic climax — full orchestra, choral voices, massive celebration",
            "scatter": "Mysterious resonant tone with magical shimmer",
            "bonus_trigger": "Dramatic cinematic impact with energy explosion",
            "free_spin": "Ethereal transition — atmosphere shift, new sonic world opening",
            "anticipation": "Building tension — low drone, heartbeat rhythm, rising pitch",
            "ambient": f"{theme} atmospheric background — subtle, immersive, loopable",
            "feature_ambient": f"Enhanced {theme} atmosphere — deeper, more intense, engaging",
        }


# ============================================================
# UPGRADE 15: Certification Path Planner
# ============================================================
# Maps the full certification journey: which test lab, which
# standards, timeline, estimated cost, submission requirements.

class CertPlanInput(BaseModel):
    target_markets: list[str] = Field(description="Target markets, e.g. ['UK', 'Malta', 'Ontario']")
    game_type: str = Field(default="video_slot", description="'video_slot', 'jackpot_slot', 'table_game', 'instant_win'")
    has_progressive_jackpot: bool = Field(default=False, description="Does the game have a progressive jackpot?")
    has_bonus_buy: bool = Field(default=False, description="Does the game have a bonus buy feature?")
    rtp: float = Field(default=96.0, description="Game RTP percentage")
    target_launch_date: str = Field(default="", description="Desired launch date, e.g. '2026-06'")


class CertificationPlannerTool(BaseTool):
    """
    Plans the full certification path for a slot game across target markets.

    Returns: recommended test lab, applicable standards, estimated timeline,
    estimated cost, submission requirements, and a step-by-step checklist.
    """

    name: str = "certification_planner"
    description: str = (
        "Plan the full certification path for a game across target markets. Returns: "
        "recommended test lab, applicable GLI/BMM standards, estimated timeline and cost, "
        "submission documentation requirements, and step-by-step checklist. Use AFTER "
        "the game design is complete to plan the road to market."
    )
    args_schema: type[BaseModel] = CertPlanInput

    CERT_DATABASE = {
        "UK": {
            "regulator": "UK Gambling Commission (UKGC)",
            "standards": ["GLI-11 v3.0", "Remote Gambling & Software Technical Standards (RTS)"],
            "test_labs": ["GLI", "BMM Testlabs", "eCOGRA", "NMi Gaming"],
            "typical_timeline_weeks": 8,
            "estimated_cost_range": "$15,000 - $30,000",
            "requirements": [
                "Full game mathematics report with 10M+ spin simulation",
                "RNG certification (if not using pre-certified RNG)",
                "Responsible gambling feature compliance (reality checks, session limits)",
                "Game rules clearly displayed",
                "Return to Player displayed to at least 2 decimal places",
                "No bonus buy feature (banned since Oct 2021)",
                "No content appealing primarily to under-18s",
                "Server-based game outcome determination",
                "Full audit trail capability",
            ],
            "notes": "UK is the most scrutinized market. Plan extra time for RTS compliance review.",
        },
        "Malta": {
            "regulator": "Malta Gaming Authority (MGA)",
            "standards": ["GLI-11 v3.0", "MGA Technical Standards"],
            "test_labs": ["GLI", "BMM Testlabs", "iTech Labs"],
            "typical_timeline_weeks": 6,
            "estimated_cost_range": "$10,000 - $20,000",
            "requirements": [
                "RNG certification",
                "Game rules and paytable display",
                "RTP within declared range",
                "Responsible gambling messaging",
                "Player history accessible",
                "Multi-currency support",
            ],
            "notes": "Slightly faster than UK. Often done in parallel.",
        },
        "Ontario": {
            "regulator": "Alcohol and Gaming Commission of Ontario (AGCO) / iGaming Ontario (iGO)",
            "standards": ["GLI-11", "AGCO iGaming Standards"],
            "test_labs": ["GLI", "BMM Testlabs", "iTech Labs", "Gaming Associates"],
            "typical_timeline_weeks": 8,
            "estimated_cost_range": "$12,000 - $25,000",
            "requirements": [
                "Full math report with RTP verification",
                "Responsible gambling tools (deposit limits, self-exclusion integration)",
                "Play break reminders",
                "Game rules in English and French",
                "Geolocation compliance",
                "Age verification integration",
            ],
            "notes": "French language support required. Strong RG focus.",
        },
        "New Jersey": {
            "regulator": "NJ Division of Gaming Enforcement (DGE)",
            "standards": ["GLI-11", "NJ DGE Technical Standards"],
            "test_labs": ["GLI", "BMM Testlabs"],
            "typical_timeline_weeks": 10,
            "estimated_cost_range": "$20,000 - $40,000",
            "requirements": [
                "Full math certification with 10M+ spin sim",
                "Geolocation system integration (GeoComply or similar)",
                "Age verification (21+ in NJ)",
                "Responsible gambling features",
                "Server location within NJ or approved jurisdiction",
                "Operator-specific integration testing",
            ],
            "notes": "Most expensive US market. Geolocation adds complexity.",
        },
        "Sweden": {
            "regulator": "Spelinspektionen",
            "standards": ["GLI-11", "Swedish Gaming Act requirements"],
            "test_labs": ["GLI", "BMM Testlabs"],
            "typical_timeline_weeks": 8,
            "estimated_cost_range": "$12,000 - $22,000",
            "requirements": [
                "No bonus buy feature",
                "No autoplay feature",
                "Deposit limit system",
                "Session time limits",
                "Panic button (immediate self-exclusion)",
                "RTP display",
                "Swedish language support",
            ],
            "notes": "Very strict feature restrictions. Bonus buy AND autoplay both banned.",
        },
        "Curacao": {
            "regulator": "Curacao Gaming Control Board",
            "standards": ["GLI-11 (recommended, not required)", "Curacao Technical Standards"],
            "test_labs": ["GLI", "iTech Labs"],
            "typical_timeline_weeks": 4,
            "estimated_cost_range": "$5,000 - $12,000",
            "requirements": [
                "Basic RNG certification",
                "Game rules display",
                "Responsible gambling messaging",
                "Basic player protection tools",
            ],
            "notes": "Fastest and cheapest. New regulations tightening requirements in 2025+.",
        },
    }

    def _run(self, target_markets: list[str], game_type: str = "video_slot",
             has_progressive_jackpot: bool = False, has_bonus_buy: bool = False,
             rtp: float = 96.0, target_launch_date: str = "") -> str:

        plan = {
            "game_type": game_type,
            "rtp": rtp,
            "target_markets": target_markets,
            "per_market": {},
            "recommended_lab": None,
            "total_timeline": {},
            "total_cost": {},
            "critical_flags": [],
            "submission_checklist": [],
            "optimization_tips": [],
        }

        total_min_cost = 0
        total_max_cost = 0
        max_weeks = 0
        lab_frequency = {}

        for market in target_markets:
            cert = self.CERT_DATABASE.get(market)
            if cert:
                # Parse cost range
                cost_str = cert["estimated_cost_range"]
                costs = re.findall(r'\$([\d,]+)', cost_str)
                min_cost = int(costs[0].replace(",", "")) if costs else 10000
                max_cost = int(costs[1].replace(",", "")) if len(costs) > 1 else min_cost

                # Add jackpot surcharge
                if has_progressive_jackpot:
                    min_cost = int(min_cost * 1.3)
                    max_cost = int(max_cost * 1.3)

                timeline = cert["typical_timeline_weeks"]
                if has_progressive_jackpot:
                    timeline += 2

                plan["per_market"][market] = {
                    "regulator": cert["regulator"],
                    "standards": cert["standards"],
                    "recommended_labs": cert["test_labs"],
                    "timeline_weeks": timeline,
                    "cost_range": f"${min_cost:,} - ${max_cost:,}",
                    "requirements": cert["requirements"],
                    "notes": cert["notes"],
                }

                total_min_cost += min_cost
                total_max_cost += max_cost
                max_weeks = max(max_weeks, timeline)

                for lab in cert["test_labs"]:
                    lab_frequency[lab] = lab_frequency.get(lab, 0) + 1

                # Check for feature conflicts
                if has_bonus_buy and market in ("UK", "Sweden", "Spain"):
                    plan["critical_flags"].append(
                        f"BLOCKER: Bonus buy is BANNED in {market}. Remove the feature "
                        f"or create a market-specific build without it."
                    )
            else:
                plan["per_market"][market] = {
                    "status": "unknown_market",
                    "note": f"No certification data for {market}. Research required.",
                }

        # Recommend the lab that covers the most markets
        if lab_frequency:
            best_lab = max(lab_frequency.items(), key=lambda x: x[1])
            plan["recommended_lab"] = {
                "name": best_lab[0],
                "covers_markets": best_lab[1],
                "reason": f"Covers {best_lab[1]}/{len(target_markets)} target markets — minimizes multi-lab coordination.",
            }

        # Timeline calculation
        # Parallel testing saves time vs sequential
        parallel_weeks = max_weeks + 2  # Allow 2 weeks for lab setup/coordination
        sequential_weeks = sum(
            plan["per_market"].get(m, {}).get("timeline_weeks", 8) for m in target_markets
        )
        plan["total_timeline"] = {
            "parallel_testing_weeks": parallel_weeks,
            "sequential_testing_weeks": sequential_weeks,
            "recommendation": "parallel",
            "note": f"Parallel testing with {plan['recommended_lab']['name'] if plan.get('recommended_lab') else 'GLI'} saves ~{sequential_weeks - parallel_weeks} weeks.",
        }

        if target_launch_date:
            plan["total_timeline"]["target_launch"] = target_launch_date
            plan["total_timeline"]["start_testing_by"] = f"~{parallel_weeks} weeks before {target_launch_date}"

        plan["total_cost"] = {
            "estimated_range": f"${total_min_cost:,} - ${total_max_cost:,}",
            "per_market_breakdown": {
                m: plan["per_market"][m].get("cost_range", "unknown")
                for m in target_markets if m in plan["per_market"]
            },
            "note": "Costs may be lower if using a single lab for multiple markets (volume discount).",
        }

        # Submission checklist
        all_requirements = set()
        for m in target_markets:
            reqs = plan["per_market"].get(m, {}).get("requirements", [])
            all_requirements.update(reqs)

        plan["submission_checklist"] = [
            "Game mathematics report (10M+ spin simulation with RTP, hit freq, volatility, max win)",
            "Paytable specification document",
            "Game rules (all supported languages)",
            "RNG certification or pre-certified RNG documentation",
            "Responsible gambling features documentation",
            "Server architecture and audit trail documentation",
            "Test environment access (staging server)",
            "Source code access (some labs require)",
        ] + sorted(all_requirements)

        # Optimization tips
        plan["optimization_tips"] = [
            "Submit to all markets simultaneously with the same lab to reduce total timeline.",
            "Pre-certify your RNG separately — it speeds up individual game submissions.",
            "Build market-specific feature toggles (e.g., bonus buy ON/OFF) rather than separate builds.",
            "Prepare the math report FIRST — it's the longest review item for every lab.",
            "Use the recommended lab's template for math reports to avoid back-and-forth.",
        ]

        if has_progressive_jackpot:
            plan["optimization_tips"].append(
                "Progressive jackpot adds ~2 weeks and ~30% cost. Ensure jackpot contribution "
                "rate documentation is ready. Some labs require separate jackpot system certification."
            )

        return json.dumps(plan, indent=2)
