"""Regression tests for deterministic prompt understanding and complete multi-part 3D models."""

import json
import struct
from unittest.mock import patch

import numpy as np
import pytest
import trimesh
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.schemas.generation import OutputFormat
from backend.app.services.generation_job_service import generation_job_service
from backend.app.services.pipeline_orchestrator import (
    GenerationPipelineOrchestrator,
    pipeline_orchestrator,
)
from backend.app.services.prompt_interpreter import (
    UnsupportedPromptError,
    interpret_prompt,
)
from backend.app.services.synthetic_adapter import SyntheticGeometryAdapter

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_state():
    generation_job_service.clear()
    app.dependency_overrides.clear()
    yield
    generation_job_service.clear()
    app.dependency_overrides.clear()


# ==============================================================================
# 1. Prompt Interpretation Tests
# ==============================================================================


@pytest.mark.parametrize(
    "prompt,expected_category,expected_subtype,expected_color,expected_material",
    [
        ("A red sports car", "car", "sports_car", "red", None),
        (
            "A futuristic red electric hypercar with aerodynamic bodywork",
            "car",
            "hypercar",
            "red",
            None,
        ),
        ("SUPERCAR WITH BLACK SPOILER", "car", "hypercar", "black", None),
        ("Sleek blue coupe-style electric vehicle", "car", "electric_car", "blue", None),
        ("A wooden dining table", "table", "dining_table", None, "wood"),
        (
            "A minimalist oak dining table with four tapered legs",
            "table",
            "dining_table",
            None,
            "oak",
        ),
        ("Round walnut coffee table", "table", "round_table", None, "walnut"),
        ("Modern office desk with drawers", "table", "desk", None, None),
        ("A humanoid robot", "robot", "humanoid", None, None),
        (
            "A futuristic humanoid robot with articulated mechanical arms",
            "robot",
            "humanoid",
            None,
            None,
        ),
        ("Heavy armored battle mech", "robot", "mech", None, None),
        ("A modern office chair", "chair", "office_chair", None, None),
        ("Royal gold throne", "chair", "throne", "gold", "gold"),
        ("A futuristic spaceship.", "spaceship", None, None, None),
        ("Silver starfighter interceptor with twin engines", "spaceship", "fighter", "silver", None),
        ("A medieval fantasy castle.", "castle", None, None, None),
        ("Weathered stone fortress with watchtowers and drawbridge", "castle", "fortress", None, "stone"),
    ],
)
def test_prompt_interpreter_classifies_short_long_synonym_and_cased_prompts(
    prompt, expected_category, expected_subtype, expected_color, expected_material
):
    parsed = interpret_prompt(prompt)
    assert parsed.category == expected_category
    assert parsed.subtype == expected_subtype
    assert parsed.primary_color == expected_color
    if expected_material is not None:
        assert expected_material in parsed.materials
    assert parsed.confidence > 0.4


def test_prompt_interpreter_clause_priority_and_feature_extraction():
    parsed_table = interpret_prompt("A minimalist oak dining table with four chairs")
    assert parsed_table.category == "table"
    assert parsed_table.style == "minimalist"
    assert "tapered" not in parsed_table.geometric_features

    parsed_robot = interpret_prompt(
        "A futuristic silver humanoid robot with articulated mechanical arms, visor, and antenna"
    )
    assert parsed_robot.category == "robot"
    assert parsed_robot.complexity == "detailed"
    assert "futuristic" == parsed_robot.style
    assert "articulated" in parsed_robot.geometric_features
    assert "visor" in parsed_robot.components
    assert "antenna" in parsed_robot.components


@pytest.mark.parametrize(
    "prompt",
    [
        "A quantum banana",
        "A fantasy dragon",
        "A low-poly medieval wooden cart",
        "A scarlet carpet",
        "asdfghjkl",
        "A healthy carrot",
        "A crystal healing potion flask",
    ],
)
def test_unsupported_prompts_never_fall_back_to_cube(prompt):
    parsed = interpret_prompt(prompt)
    assert parsed.category is None
    with pytest.raises(UnsupportedPromptError):
        SyntheticGeometryAdapter.generate_scene(prompt)
    with pytest.raises(UnsupportedPromptError):
        SyntheticGeometryAdapter.generate(prompt)


# ==============================================================================
# 2. Complete Multi-Part / Multi-Material Procedural Models
# ==============================================================================


@pytest.mark.parametrize(
    "prompt,min_parts,min_materials,required_substrings",
    [
        (
            "A futuristic red electric hypercar with aerodynamic bodywork",
            85,
            8,
            ("body_shell", "cabin", "windshield", "tire_", "rim_", "headlight", "taillight", "bumper", "spoiler", "mirror", "grille", "door"),
        ),
        (
            "A minimalist oak dining table with four tapered legs",
            20,
            3,
            ("tabletop", "apron_", "leg_", "stretcher", "corner_joint", "foot_ferrule"),
        ),
        (
            "Round walnut pedestal table",
            10,
            3,
            ("tabletop_slab", "pedestal_column", "pedestal_foot_"),
        ),
        (
            "A modern office chair",
            24,
            3,
            ("base_spoke_", "caster_wheel_", "gas_lift", "seat_cushion", "armrest_", "backrest_", "headrest"),
        ),
        (
            "A wooden armchair with cushions",
            20,
            3,
            ("seat_frame", "seat_cushion", "leg_", "arm_rail_", "back_stile_"),
        ),
        (
            "A futuristic spaceship with swept wings and engine pods",
            38,
            5,
            ("fuselage", "nose_cone", "cockpit_canopy", "wing_main_", "engine_nacelle_", "thruster_core_", "landing_skid_"),
        ),
        (
            "A medieval stone castle with towers, battlements, and drawbridge",
            80,
            5,
            ("foundation_plinth", "curtain_wall_", "tower_shaft_", "tower_roof_", "tower_merlon_", "gate_door_wood", "drawbridge_deck", "keep_main_body"),
        ),
        (
            "A futuristic humanoid robot with articulated mechanical arms",
            55,
            3,
            ("foot_sole_", "shin_greave_", "knee_joint_", "thigh_armor_", "torso_chest", "chest_reactor_core", "head_helmet", "optic_eye_", "shoulder_joint_", "elbow_joint_", "hand_palm_", "finger_"),
        ),
    ],
)
def test_complete_procedural_models_have_expected_parts_materials_and_orientation(
    prompt, min_parts, min_materials, required_substrings
):
    scene = SyntheticGeometryAdapter.generate_scene(prompt)
    assert isinstance(scene, trimesh.Scene)
    assert scene.metadata["is_synthetic"] is True
    assert len(scene.geometry) >= min_parts

    # Grounded flush on Y=0
    assert scene.bounds is not None
    assert scene.bounds[0][1] == pytest.approx(0.0, abs=1e-5)

    part_names = list(scene.geometry.keys())
    for needle in required_substrings:
        assert any(needle in name for name in part_names), (
            f"Expected part containing '{needle}' for prompt '{prompt}', got sample: {part_names[:15]}"
        )

    material_names = {
        geom.visual.material.name
        for geom in scene.geometry.values()
        if getattr(geom.visual, "material", None) is not None
    }
    assert len(material_names) >= min_materials

    # Every sub-mesh must be non-empty and finite
    for name, geom in scene.geometry.items():
        assert len(geom.vertices) > 0, f"{name} has no vertices"
        assert len(geom.faces) > 0, f"{name} has no faces"
        assert np.isfinite(geom.vertices).all(), f"{name} has non-finite vertices"


def test_castle_and_robot_are_properly_upright_y_up():
    castle = SyntheticGeometryAdapter.generate("A medieval fantasy castle")
    c_ext = castle.extents  # [X, Y, Z]
    assert c_ext[1] > 3.0, f"Castle height should exceed 3.0m with upright towers/flagpole, got {c_ext}"

    robot = SyntheticGeometryAdapter.generate("A humanoid robot")
    r_ext = robot.extents  # [X, Y, Z]
    # Humanoid robot must be taller (Y) than wide (X) and deeper than flat
    assert r_ext[1] > r_ext[0] * 1.6, f"Robot should be taller than wide, got extents={r_ext}"
    assert r_ext[1] > r_ext[2] * 2.0, f"Robot should stand upright along Y, got extents={r_ext}"


def test_electric_hypercar_omits_exhaust_and_includes_lightbar():
    ev_scene = SyntheticGeometryAdapter.generate_scene(
        "A futuristic red electric hypercar with aerodynamic bodywork"
    )
    ev_names = list(ev_scene.geometry.keys())
    assert "taillight_lightbar" in ev_names
    assert not any("exhaust_tip" in n for n in ev_names)

    ice_scene = SyntheticGeometryAdapter.generate_scene("A red sports car")
    ice_names = list(ice_scene.geometry.keys())
    assert any("exhaust_tip" in n for n in ice_names)


# ==============================================================================
# 3. End-to-End API, Unsupported Prompt Rejection & GLB Export
# ==============================================================================


def test_api_returns_actionable_failure_for_unsupported_prompt(monkeypatch, tmp_path):
    monkeypatch.setenv("POLYGEN_PIPELINE_ADAPTER", "synthetic")
    custom_dir = tmp_path / "assets"
    custom_dir.mkdir(parents=True, exist_ok=True)

    no_raise_client = TestClient(app, raise_server_exceptions=False)
    with patch.object(pipeline_orchestrator, "output_dir", custom_dir):
        submit_resp = no_raise_client.post(
            "/api/v1/generations",
            json={"prompt": "A quantum banana", "output_format": "glb"},
        )
        assert submit_resp.status_code == 202
        job_id = submit_resp.json()["job_id"]

        status_resp = no_raise_client.get(f"/api/v1/generations/{job_id}")
        assert status_resp.status_code == 200
        job = status_resp.json()
        assert job["status"] == "failed"
        assert job["model_url"] is None
        assert "Supported categories:" in (job["error_message"] or "")

        # Asset endpoint must refuse failed job
        asset_resp = no_raise_client.get(f"/api/v1/generations/{job_id}/asset")
        assert asset_resp.status_code == 409


def test_api_hypercar_glb_export_preserves_multimaterial_and_prompt(monkeypatch, tmp_path):
    monkeypatch.setenv("POLYGEN_PIPELINE_ADAPTER", "synthetic")
    custom_dir = tmp_path / "assets"
    custom_dir.mkdir(parents=True, exist_ok=True)
    prompt = "A futuristic red electric hypercar with aerodynamic bodywork"

    with (
        patch.object(pipeline_orchestrator, "output_dir", custom_dir),
        patch.object(
            pipeline_orchestrator.neural_adapter,
            "generate",
            side_effect=AssertionError("Neural adapter must remain isolated in synthetic mode"),
        ),
    ):
        submit_resp = client.post(
            "/api/v1/generations",
            json={"prompt": prompt, "output_format": "glb"},
        )
        assert submit_resp.status_code == 202
        submitted = submit_resp.json()
        assert submitted["prompt"] == prompt
        job_id = submitted["job_id"]

        status_resp = client.get(f"/api/v1/generations/{job_id}")
        assert status_resp.status_code == 200
        job_data = status_resp.json()
        assert job_data["status"] == "completed"
        assert job_data["prompt"] == prompt

        asset_resp = client.get(job_data["model_url"])
        assert asset_resp.status_code == 200
        assert asset_resp.headers["content-type"] == "model/gltf-binary"
        assert asset_resp.content[:4] == b"glTF"

        json_len = struct.unpack("<I", asset_resp.content[12:16])[0]
        gltf_json = json.loads(asset_resp.content[20:20 + json_len].decode("utf-8"))
        assert len(gltf_json["materials"]) >= 8
        assert len(gltf_json["meshes"]) >= 85


def test_orchestrator_neural_mode_never_falls_back_to_synthetic(tmp_path):
    class FailingNeuralAdapter:
        def generate(self, prompt):
            raise RuntimeError("Neural inference boom")

    orch = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
        neural_adapter=FailingNeuralAdapter(),
    )
    job = generation_job_service.create_job(
        prompt="A red sports car",
        output_format=OutputFormat.GLB,
    )
    with patch.object(
        SyntheticGeometryAdapter,
        "generate_scene",
        side_effect=AssertionError("Synthetic fallback must never run in neural mode"),
    ):
        with pytest.raises(Exception):
            orch.run_pipeline(job.job_id, job.prompt, OutputFormat.GLB, adapter_name="neural")

    updated = generation_job_service.get_job(job.job_id)
    assert updated.status.value == "failed"
    assert updated.model_url is None


EXACT_REPRO_HYPERCAR_PROMPT = (
    "A futuristic electric hypercar with an aerodynamic low-profile body, "
    "aggressive front splitter, sculpted side air intakes, LED headlights, "
    "panoramic glass canopy, wide performance tires, carbon-fiber details, "
    "and metallic crimson-red paint."
)


@pytest.mark.parametrize(
    "prompt,expected_category,min_meshes,min_materials,required_nodes",
    [
        (
            EXACT_REPRO_HYPERCAR_PROMPT,
            "car",
            85,
            8,
            ("body_shell_main", "front_splitter", "side_intake_left", "headlight_lens_left", "cabin_glasshouse", "tire_front_left", "spoiler_blade"),
        ),
        (
            "A wooden dining table",
            "table",
            20,
            3,
            ("tabletop_main", "apron_front", "leg_fl", "stretcher_center_rail"),
        ),
        (
            "A modern office chair",
            "chair",
            24,
            3,
            ("base_hub", "caster_wheel_1", "seat_cushion", "backrest_cushion", "headrest_pad"),
        ),
        (
            "A futuristic spaceship",
            "spaceship",
            38,
            5,
            ("fuselage_core", "nose_cone", "cockpit_canopy", "wing_main_port", "thruster_core_outer_port"),
        ),
        (
            "A castle",
            "castle",
            80,
            5,
            ("foundation_plinth", "curtain_wall_back", "tower_shaft_fl", "tower_roof_fl", "gate_door_wood", "keep_main_body"),
        ),
        (
            "A humanoid robot",
            "robot",
            55,
            3,
            ("foot_sole_left", "knee_joint_left", "torso_chest", "chest_reactor_core", "head_helmet", "shoulder_joint_left", "hand_palm_left"),
        ),
    ],
)
def test_exact_exported_glb_verified_for_repro_hypercar_and_all_categories(
    monkeypatch, tmp_path, prompt, expected_category, min_meshes, min_materials, required_nodes
):
    from backend.app.services.pipeline_orchestrator import verify_exported_glb

    monkeypatch.setenv("POLYGEN_PIPELINE_ADAPTER", "synthetic")
    custom_dir = tmp_path / "assets"
    custom_dir.mkdir(parents=True, exist_ok=True)

    parsed = interpret_prompt(prompt)
    assert parsed.category == expected_category

    with patch.object(pipeline_orchestrator, "output_dir", custom_dir):
        submit_resp = client.post(
            "/api/v1/generations",
            json={"prompt": prompt, "output_format": "glb"},
        )
        assert submit_resp.status_code == 202
        job_id = submit_resp.json()["job_id"]

        status_resp = client.get(f"/api/v1/generations/{job_id}")
        assert status_resp.status_code == 200
        job_data = status_resp.json()
        assert job_data["status"] == "completed"

        glb_path = custom_dir / f"{job_id}.glb"
        stats = verify_exported_glb(glb_path, expected_multi_part=True)
        assert stats["scenes"] == 1
        assert stats["meshes"] >= min_meshes
        assert stats["nodes"] >= min_meshes
        assert stats["materials"] >= min_materials
        assert stats["triangles"] > 12

        asset_resp = client.get(job_data["model_url"])
        assert asset_resp.status_code == 200
        assert asset_resp.content == glb_path.read_bytes()

        json_len = struct.unpack("<I", asset_resp.content[12:16])[0]
        gltf = json.loads(asset_resp.content[20 : 20 + json_len].decode("utf-8"))
        node_names = {n.get("name") for n in gltf.get("nodes", [])}
        for required in required_nodes:
            assert required in node_names, f"Missing node '{required}' for {expected_category}"


def test_placeholder_12_triangle_cube_cannot_be_marked_completed(tmp_path):
    """Ensure a 12-triangle box returned for a complex category fails verification."""
    from backend.app.services.pipeline_orchestrator import PipelineExecutionError

    orch = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
    )
    job = generation_job_service.create_job(
        prompt=EXACT_REPRO_HYPERCAR_PROMPT,
        output_format=OutputFormat.GLB,
    )
    fake_cube = trimesh.creation.box(extents=(1.0, 1.0, 1.0))

    with patch.object(SyntheticGeometryAdapter, "generate_scene", return_value=fake_cube):
        with pytest.raises(PipelineExecutionError, match="12-triangle placeholder"):
            orch.run_pipeline(job.job_id, job.prompt, OutputFormat.GLB, adapter_name="synthetic")

    updated = generation_job_service.get_job(job.job_id)
    assert updated.status.value == "failed"
    assert updated.model_url is None


@pytest.mark.parametrize(
    "bad_bytes",
    [
        b"",
        b"not a glb",
        b"glTF\x02\x00\x00\x00\x14\x00\x00\x00\x00\x00\x00\x00JSON",
    ],
)
def test_empty_or_corrupt_glb_cannot_be_marked_completed(tmp_path, bad_bytes):
    from backend.app.services.pipeline_orchestrator import PipelineExecutionError

    class BrokenExporter:
        def export(self, mesh, file_format="glb", filename=None):
            out = tmp_path / "assets" / f"{filename}.glb"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(bad_bytes)
            return out

    orch = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
        exporter=BrokenExporter(),
    )
    job = generation_job_service.create_job(
        prompt=EXACT_REPRO_HYPERCAR_PROMPT,
        output_format=OutputFormat.GLB,
    )

    with pytest.raises(PipelineExecutionError, match="Exported GLB file"):
        orch.run_pipeline(job.job_id, job.prompt, OutputFormat.GLB, adapter_name="synthetic")

    updated = generation_job_service.get_job(job.job_id)
    assert updated.status.value == "failed"
    assert updated.model_url is None
