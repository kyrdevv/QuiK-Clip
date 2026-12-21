"""Tests for reusable campaign / bounty profiles and watermark filter generation."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import zlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from dropzone_clipper.campaigns import (
    VALID_WATERMARK_POSITIONS,
    CampaignProfile,
    WatermarkSpec,
    build_watermark_filter,
    campaign_to_overrides,
    enforce_strict_duration,
    list_campaigns,
    load_campaign,
    validate_campaign_name,
)
from dropzone_clipper.config import apply_overrides, load_config
from dropzone_clipper.paths import resolve_campaign_dirs

REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_solid_rgba_png(width: int, height: int, rgba: tuple[int, int, int, int]) -> bytes:
    """Create a valid RGBA PNG using stdlib zlib + struct only."""

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    r, g, b, a = rgba
    row = b"\x00" + bytes((r, g, b, a)) * width
    raw_scanlines = row * height
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw_scanlines, level=6))
        + _chunk(b"IEND", b"")
    )


def test_example_bounty_root_and_bundled_byte_identical() -> None:
    root_copy = REPO_ROOT / "campaigns" / "example_bounty.json"
    bundled_copy = REPO_ROOT / "src" / "dropzone_clipper" / "data" / "campaigns" / "example_bounty.json"
    assert root_copy.is_file()
    assert bundled_copy.is_file()
    assert root_copy.read_bytes() == bundled_copy.read_bytes()

    profile = load_campaign("example_bounty", root_dir=REPO_ROOT)
    assert profile.name == "example_bounty"
    assert profile.watermark is None
    assert profile.strict_duration is True
    assert profile.min_duration_sec == 20.0
    assert profile.max_duration_sec == 45.0
    assert profile.clip_len_sec == 30.0
    assert profile.max_hashtags == 4
    assert profile.safe_zone == "universal"
    assert profile.censor == {"enabled": True, "audio_mode": "mute"}
    assert profile.post_extra_lines is not None
    assert any("{handle}" in ln and "{credit}" in ln for ln in profile.post_extra_lines)


def test_load_json_and_toml_profiles(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    camp_dir = tmp_path / "campaigns"
    camp_dir.mkdir()
    monkeypatch.setenv("QUIK_CLIP_CAMPAIGNS_DIR", str(camp_dir))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))

    logo = camp_dir / "sponsor.png"
    logo.write_bytes(_make_solid_rgba_png(32, 16, (255, 0, 0, 255)))

    json_file = camp_dir / "alpha_json.json"
    json_file.write_text(
        json.dumps(
            {
                "name": "alpha_json",
                "description": "JSON bounty",
                "watermark": {
                    "path": "sponsor.png",
                    "position": "bottom-right",
                    "scale": 0.22,
                    "opacity": 0.75,
                    "margin_x": 40,
                    "margin_y": 90,
                },
                "hashtags": ["#alpha", "#bounty"],
                "max_hashtags": 3,
                "post_description": "Sponsored clip",
                "post_extra_lines": ["By {handle}", "Credit {credit}"],
                "handle": "@alpha",
                "min_duration_sec": 15.0,
                "max_duration_sec": 40.0,
                "clip_len_sec": 28.0,
                "strict_duration": True,
                "censor": {"enabled": True, "audio_mode": "bleep"},
                "mode": "split",
                "caption_style": "hormozi",
                "safe_zone": "tiktok",
                "bg_preset": "cozy_lofi",
                "export_kits": True,
                "overrides": {"render": {"fps": 60}},
            }
        ),
        encoding="utf-8",
    )

    toml_file = camp_dir / "beta_toml.toml"
    toml_file.write_text(
        """
name = "beta_toml"
description = "TOML bounty"
hashtags = ["#beta", "#clips"]
max_hashtags = 4
handle = "@beta"
min_duration_sec = 20.0
max_duration_sec = 50.0
clip_len_sec = 30.0
strict_duration = true
mode = "blur"
caption_style = "mrbeast"
safe_zone = "reels"
bg_preset = "comedy_gaming"
export_kits = false

[watermark]
path = "assets/missing_logo.png"
position = "top-left"
scale = 0.15
opacity = 0.9
margin_x = 24
margin_y = 64

[censor]
enabled = true
audio_mode = "mute"

[overrides.render]
cq = 22
""".strip()
        + "\n",
        encoding="utf-8",
    )

    p_json = load_campaign("alpha_json", root_dir=tmp_path)
    assert p_json.name == "alpha_json"
    assert p_json.watermark is not None
    assert p_json.watermark.path == str(logo.resolve())
    assert p_json.watermark.position == "bottom-right"
    assert p_json.watermark.scale == pytest.approx(0.22)
    assert p_json.watermark.opacity == pytest.approx(0.75)
    assert p_json.hashtags == ("#alpha", "#bounty")
    assert p_json.export_kits is True
    assert p_json.overrides == {"render": {"fps": 60}}

    p_toml = load_campaign("beta_toml", root_dir=tmp_path)
    assert p_toml.name == "beta_toml"
    assert p_toml.description == "TOML bounty"
    assert p_toml.watermark is not None
    # Non-existent relative path preserves normalized relative form
    assert p_toml.watermark.path == str(Path("assets/missing_logo.png"))
    assert p_toml.watermark.position == "top-left"
    assert p_toml.mode == "blur"
    assert p_toml.caption_style == "mrbeast"
    assert p_toml.safe_zone == "reels"
    assert p_toml.bg_preset == "comedy_gaming"
    assert p_toml.export_kits is False
    assert p_toml.overrides == {"render": {"cq": 22}}

    # Direct file path load works when allow_file_path=True
    p_direct = load_campaign(str(toml_file), root_dir=tmp_path, allow_file_path=True)
    assert p_direct.name == "beta_toml"


def test_watermark_relative_path_falls_back_to_root_dir(tmp_path: Path) -> None:
    root_dir = tmp_path / "workspace"
    (root_dir / "assets").mkdir(parents=True)
    root_logo = root_dir / "assets" / "brand.png"
    root_logo.write_bytes(_make_solid_rgba_png(16, 16, (0, 255, 0, 255)))

    prof_dir = tmp_path / "external_profiles"
    prof_dir.mkdir()
    prof_file = prof_dir / "brand_test.json"
    prof_file.write_text(
        json.dumps({"watermark": {"path": "assets/brand.png"}}),
        encoding="utf-8",
    )

    profile = load_campaign(str(prof_file), root_dir=root_dir, allow_file_path=True)
    assert profile.watermark is not None
    assert profile.watermark.path == str(root_logo.resolve())


@pytest.mark.parametrize(
    ("payload", "match"),
    [
        ({"watermark": {"position": "center-left"}}, "watermark.position"),
        ({"watermark": {"scale": 0.01}}, "watermark.scale"),
        ({"watermark": {"scale": 0.75}}, "watermark.scale"),
        ({"watermark": {"opacity": -0.1}}, "watermark.opacity"),
        ({"watermark": {"opacity": 1.2}}, "watermark.opacity"),
        ({"watermark": {"margin_x": -5}}, "watermark.margin_x"),
        ({"min_duration_sec": 0.0}, "min_duration_sec"),
        ({"max_duration_sec": -10.0}, "max_duration_sec"),
        ({"clip_len_sec": 0.0}, "clip_len_sec"),
        ({"min_duration_sec": 45.0, "max_duration_sec": 20.0}, "min_duration_sec"),
        ({"mode": "invalid_layout"}, "mode"),
        ({"censor": {"enabled": True, "audio_mode": "beep"}}, "censor.audio_mode"),
    ],
)
def test_validation_errors(tmp_path: Path, payload: dict[str, object], match: str) -> None:
    bad_file = tmp_path / "bad_profile.json"
    bad_file.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        load_campaign(str(bad_file), root_dir=tmp_path, allow_file_path=True)


def test_directory_precedence_shadowing_and_list_campaigns(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env_dir = tmp_path / "env_campaigns"
    xdg_root = tmp_path / "xdg"
    xdg_dir = xdg_root / "quik-clip" / "campaigns"
    root_dir = tmp_path / "repo_root"
    root_camp_dir = root_dir / "campaigns"
    for d in (env_dir, xdg_dir, root_camp_dir):
        d.mkdir(parents=True)

    monkeypatch.setenv("QUIK_CLIP_CAMPAIGNS_DIR", str(env_dir))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_root))

    dirs = resolve_campaign_dirs(root_dir)
    assert dirs[0] == env_dir.resolve()
    assert dirs[1] == xdg_dir.resolve()
    assert dirs[2] == root_camp_dir.resolve()
    assert dirs[3] == (REPO_ROOT / "src" / "dropzone_clipper" / "data" / "campaigns").resolve()
    assert len(dirs) == len(set(dirs))

    # Deduplication when env_dir equals root_camp_dir
    monkeypatch.setenv("QUIK_CLIP_CAMPAIGNS_DIR", str(root_camp_dir))
    dedup_dirs = resolve_campaign_dirs(root_dir)
    assert dedup_dirs[0] == root_camp_dir.resolve()
    assert dedup_dirs.count(root_camp_dir.resolve()) == 1
    monkeypatch.setenv("QUIK_CLIP_CAMPAIGNS_DIR", str(env_dir))

    # Shadowing: env_dir overrides repo_root and bundled example_bounty
    (env_dir / "example_bounty.json").write_text(
        json.dumps({"name": "example_bounty", "description": "ENV OVERRIDE", "strict_duration": False}),
        encoding="utf-8",
    )
    (xdg_dir / "xdg_only.toml").write_text(
        'name = "xdg_only"\ndescription = "From XDG"\nstrict_duration = true\n',
        encoding="utf-8",
    )
    (root_camp_dir / "repo_only.json").write_text(
        json.dumps(
            {
                "name": "repo_only",
                "description": "From repo",
                "watermark": {"path": "logo.png"},
                "censor": {"enabled": True},
            }
        ),
        encoding="utf-8",
    )
    # Malformed file should be skipped with stderr warning
    (env_dir / "broken.json").write_text("{not valid json", encoding="utf-8")

    loaded = load_campaign("example_bounty", root_dir=root_dir)
    assert loaded.description == "ENV OVERRIDE"
    assert loaded.source_path == str((env_dir / "example_bounty.json").resolve())

    listed = list_campaigns(root_dir=root_dir)
    captured = capsys.readouterr()
    assert captured.out == ""  # zero stdout prints
    assert "broken.json" in captured.err

    names = [item["name"] for item in listed]
    assert names == sorted(names)
    assert "example_bounty" in names
    assert "xdg_only" in names
    assert "repo_only" in names
    assert "broken" not in names

    by_name = {item["name"]: item for item in listed}
    assert by_name["example_bounty"]["description"] == "ENV OVERRIDE"
    assert by_name["example_bounty"]["strict_duration"] is False
    assert by_name["example_bounty"]["has_watermark"] is False
    assert by_name["example_bounty"]["censor_enabled"] is False
    assert by_name["repo_only"]["has_watermark"] is True
    assert by_name["repo_only"]["censor_enabled"] is True
    assert by_name["xdg_only"]["strict_duration"] is True


@pytest.mark.parametrize(
    "bad_name",
    [
        "../etc/passwd",
        "a/b",
        "a\\b",
        "foo..bar",
        "null\x00byte",
        "",
        ".leading_dot",
        "-leading_dash",
        "a" * 65,
        "has space",
        "line\nbreak",
    ],
)
def test_path_traversal_and_invalid_name_rejection(tmp_path: Path, bad_name: str) -> None:
    with pytest.raises(ValueError):
        validate_campaign_name(bad_name)
    with pytest.raises(ValueError):
        load_campaign(bad_name, root_dir=tmp_path, allow_file_path=False)


def test_allow_file_path_false_blocks_existing_file(tmp_path: Path) -> None:
    valid_file = tmp_path / "legit.json"
    valid_file.write_text(json.dumps({"name": "legit"}), encoding="utf-8")

    assert load_campaign(str(valid_file), allow_file_path=True).name == "legit"
    with pytest.raises(ValueError):
        load_campaign(str(valid_file), allow_file_path=False)
    with pytest.raises(FileNotFoundError) as exc_info:
        load_campaign("definitely_missing_campaign_xyz", root_dir=tmp_path, allow_file_path=False)
    assert str(exc_info.value) == "Campaign profile 'definitely_missing_campaign_xyz' not found"
    assert str(tmp_path) not in str(exc_info.value)


def test_symlink_escape_and_remote_watermark_containment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root_dir = tmp_path / "workspace"
    camp_dir = root_dir / "campaigns"
    camp_dir.mkdir(parents=True)
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()

    monkeypatch.setenv("QUIK_CLIP_CAMPAIGNS_DIR", str(camp_dir))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))

    secret_profile = outside_dir / "secret.json"
    secret_profile.write_text(json.dumps({"name": "evil_link", "description": "Escaped"}), encoding="utf-8")
    (camp_dir / "evil_link.json").symlink_to(secret_profile)

    legit_logo = camp_dir / "ok_logo.png"
    legit_logo.write_bytes(_make_solid_rgba_png(16, 16, (0, 255, 0, 255)))
    (camp_dir / "legit_camp.json").write_text(
        json.dumps({"name": "legit_camp", "watermark": {"path": "ok_logo.png"}}),
        encoding="utf-8",
    )

    # list_campaigns skips symlinked profile
    listed = list_campaigns(root_dir=root_dir)
    names = [c["name"] for c in listed]
    assert "legit_camp" in names
    assert "evil_link" not in names

    # load_campaign rejects symlinked profile for both remote and directory lookup
    with pytest.raises(ValueError, match="[Ss]ymlink"):
        load_campaign("evil_link", root_dir=root_dir, allow_file_path=False)
    with pytest.raises(ValueError, match="[Ss]ymlink"):
        load_campaign("evil_link", root_dir=root_dir, allow_file_path=True)

    # Relative watermark escaping via ../ rejected when allow_file_path=False
    outside_png = outside_dir / "secret.png"
    outside_png.write_bytes(_make_solid_rgba_png(16, 16, (255, 0, 0, 255)))
    (camp_dir / "wm_traversal.json").write_text(
        json.dumps({"name": "wm_traversal", "watermark": {"path": "../../outside/secret.png"}}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="watermark.path"):
        load_campaign("wm_traversal", root_dir=root_dir, allow_file_path=False)

    # Watermark symlink pointing outside rejected when allow_file_path=False
    wm_symlink = camp_dir / "wm_link.png"
    wm_symlink.symlink_to(outside_png)
    (camp_dir / "wm_symlink_camp.json").write_text(
        json.dumps({"name": "wm_symlink_camp", "watermark": {"path": "wm_link.png"}}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="watermark.path"):
        load_campaign("wm_symlink_camp", root_dir=root_dir, allow_file_path=False)

    # Overrides-based watermark traversal rejected when allow_file_path=False
    (camp_dir / "wm_ov_traversal.json").write_text(
        json.dumps(
            {
                "name": "wm_ov_traversal",
                "overrides": {"render": {"watermark": {"path": "../../outside/secret.png"}}},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="watermark.path"):
        load_campaign("wm_ov_traversal", root_dir=root_dir, allow_file_path=False)

    # Legitimate relative watermark inside search_dir still succeeds when allow_file_path=False
    ok_prof = load_campaign("legit_camp", root_dir=root_dir, allow_file_path=False)
    assert ok_prof.watermark is not None
    assert ok_prof.watermark.path == str(legit_logo.resolve())


def test_campaign_to_overrides_accuracy_and_non_empty_only(tmp_path: Path) -> None:
    empty_profile = CampaignProfile(name="empty")
    assert campaign_to_overrides(empty_profile) == {}

    profile = CampaignProfile(
        name="sponsor_pack",
        watermark=WatermarkSpec(
            path="/tmp/wm.png",
            position="bottom-left",
            scale=0.20,
            opacity=0.80,
            margin_x=30,
            margin_y=110,
        ),
        hashtags=("#bounty", "#gaming"),
        max_hashtags=3,
        post_description="Sponsor copy",
        post_extra_lines=("Line 1 {handle}",),
        handle="@sponsor",
        min_duration_sec=20.0,
        max_duration_sec=45.0,
        clip_len_sec=30.0,
        strict_duration=True,
        censor={"enabled": True, "audio_mode": "mute"},
        mode="split",
        caption_style="hormozi",
        safe_zone="universal",
        bg_preset="cozy_lofi",
        export_kits=True,
        overrides={
            "render": {"fps": 60, "max_hashtags": 99},
            "censor": {"custom_words": ["heck"]},
        },
    )

    ov = campaign_to_overrides(profile)
    assert ov["render"]["fps"] == 60
    assert ov["render"]["max_hashtags"] == 3  # typed field wins over overrides
    assert ov["render"]["default_hashtags"] == ["#bounty", "#gaming"]
    assert ov["render"]["post_description"] == "Sponsor copy"
    assert ov["render"]["post_extra_lines"] == ["Line 1 {handle}"]
    assert ov["render"]["watermark"] == {
        "path": "/tmp/wm.png",
        "position": "bottom-left",
        "scale": 0.20,
        "opacity": 0.80,
        "margin_x": 30,
        "margin_y": 110,
    }
    assert ov["reframe"] == {"handle": "@sponsor", "default_mode": "split"}
    assert ov["captions"] == {"preset": "hormozi", "safe_zone": "universal"}
    assert ov["bg_music"] == {"preset": "cozy_lofi"}
    assert ov["detection"] == {
        "min_duration_sec": 20.0,
        "max_duration_sec": 45.0,
        "clip_len_sec": 30.0,
        "strict_duration": True,
    }
    assert ov["censor"] == {"custom_words": ["heck"], "enabled": True, "audio_mode": "mute"}
    assert "export_kits" not in ov

    # Mutating returned dict must not mutate profile.overrides or profile.censor
    ov["render"]["fps"] = 24
    ov["censor"]["enabled"] = False
    assert profile.overrides["render"]["fps"] == 60
    assert profile.censor is not None and profile.censor["enabled"] is True

    # Must merge cleanly into Config via apply_overrides (fresh call unaffected by prior mutation)
    cfg = apply_overrides(load_config(root_dir=tmp_path), campaign_to_overrides(profile))
    assert cfg.render.fps == 60
    assert cfg.render.max_hashtags == 3
    assert cfg.render.default_hashtags == ("#bounty", "#gaming")
    assert cfg.reframe.handle == "@sponsor"
    assert cfg.captions.preset == "hormozi"
    assert cfg.captions.safe_zone == "universal"
    assert cfg.bg_music.preset == "cozy_lofi"
    assert cfg.detection.min_duration_sec == 20.0
    assert cfg.detection.max_duration_sec == 45.0
    assert cfg.detection.clip_len_sec == 30.0


def test_enforce_strict_duration() -> None:
    # Within bounds
    assert enforce_strict_duration(10.0, 35.0, min_duration_sec=20.0, max_duration_sec=45.0, strict=True) == (
        10.0,
        35.0,
    )
    # Within 50ms tolerance on both boundaries
    assert enforce_strict_duration(0.0, 19.96, min_duration_sec=20.0, max_duration_sec=45.0, strict=True) == (
        0.0,
        19.96,
    )
    assert enforce_strict_duration(0.0, 45.04, min_duration_sec=20.0, max_duration_sec=45.0, strict=True) == (
        0.0,
        45.04,
    )
    # Too short / too long when strict=True
    with pytest.raises(ValueError, match="shorter"):
        enforce_strict_duration(5.0, 24.0, min_duration_sec=20.0, max_duration_sec=45.0, strict=True)
    with pytest.raises(ValueError, match="exceeds"):
        enforce_strict_duration(0.0, 46.0, min_duration_sec=20.0, max_duration_sec=45.0, strict=True)
    # strict=False passes through unchanged even outside bounds
    assert enforce_strict_duration(0.0, 5.0, min_duration_sec=20.0, max_duration_sec=45.0, strict=False) == (
        0.0,
        5.0,
    )
    assert enforce_strict_duration(0.0, 90.0, min_duration_sec=20.0, max_duration_sec=45.0, strict=False) == (
        0.0,
        90.0,
    )


@pytest.mark.parametrize(
    ("position", "expected_x", "expected_y"),
    [
        ("top-left", "36", "120"),
        ("top-right", "W-w-36", "120"),
        ("bottom-left", "36", "H-h-120"),
        ("bottom-right", "W-w-36", "H-h-120"),
        ("top-center", "(W-w)/2", "120"),
        ("bottom-center", "(W-w)/2", "H-h-120"),
    ],
)
def test_build_watermark_filter_all_six_positions(
    position: str,
    expected_x: str,
    expected_y: str,
) -> None:
    wm = WatermarkSpec(path="logo.png", position=position, scale=0.20, opacity=0.85, margin_x=36, margin_y=120)
    flt = build_watermark_filter(wm, 2, "[base]", "[outv]", out_w=1080, out_h=1920)
    assert flt == (
        "[2:v]scale=216:-1:flags=lanczos,format=rgba,colorchannelmixer=aa=0.850[wm_layer];"
        f"[base][wm_layer]overlay=x={expected_x}:y={expected_y}:eof_action=repeat:format=auto[outv]"
    )

    # Also verify unbracketed labels and duck-typed objects produce identical output
    duck = SimpleNamespace(path="logo.png", position=position, scale=0.20, opacity=0.85, margin_x=36, margin_y=120)
    flt_duck = build_watermark_filter(duck, 2, "base", "outv", out_w=1080, out_h=1920)
    assert flt_duck == flt


def test_valid_watermark_positions_tuple() -> None:
    assert VALID_WATERMARK_POSITIONS == (
        "top-left",
        "top-right",
        "bottom-left",
        "bottom-right",
        "top-center",
        "bottom-center",
    )


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_ffmpeg_png_watermark_overlay_top_right(tmp_path: Path) -> None:
    """Real FFmpeg integration test: overlay bright red RGBA PNG in top-right of 1080x1920 black video."""
    base_video = tmp_path / "black.mp4"
    wm_png = tmp_path / "red_wm.png"
    out_video = tmp_path / "watermarked.mp4"

    wm_png.write_bytes(_make_solid_rgba_png(200, 80, (255, 0, 0, 255)))

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=1080x1920:d=1:r=30",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            str(base_video),
        ],
        check=True,
    )

    wm = WatermarkSpec(
        path=str(wm_png),
        position="top-right",
        scale=0.20,
        opacity=0.85,
        margin_x=36,
        margin_y=120,
    )
    wm_filter = build_watermark_filter(wm, 1, "[0:v]", "[outv]", out_w=1080, out_h=1920)

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(base_video),
            "-i",
            str(wm_png),
            "-filter_complex",
            wm_filter,
            "-map",
            "[outv]",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            str(out_video),
        ],
        check=True,
    )
    assert out_video.is_file() and out_video.stat().st_size > 0

    # Decode first frame as raw RGB24 (1080 * 1920 * 3 bytes)
    probe = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(out_video),
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        check=True,
        capture_output=True,
    )
    raw = probe.stdout
    width, height = 1080, 1920
    assert len(raw) == width * height * 3

    def _rgb_at(x: int, y: int) -> tuple[int, int, int]:
        idx = (y * width + x) * 3
        return (raw[idx], raw[idx + 1], raw[idx + 2])

    # Watermark width = round(1080 * 0.20) = 216, height = round(216 * 80 / 200) = 86
    # Top-right box: x in [1080 - 216 - 36, 1080 - 36] = [828, 1044], y in [120, 206]
    tr_r, tr_g, tr_b = _rgb_at(936, 163)
    assert tr_r >= 170 and tr_g <= 35 and tr_b <= 35, f"Expected red pixel in top-right, got {(tr_r, tr_g, tr_b)}"

    # Bottom-left pixel must remain black
    bl_r, bl_g, bl_b = _rgb_at(100, 1800)
    assert bl_r <= 20 and bl_g <= 20 and bl_b <= 20, f"Expected black pixel in bottom-left, got {(bl_r, bl_g, bl_b)}"
