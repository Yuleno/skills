from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


TEST_DIR = Path(__file__).resolve().parent
SKILL_DIR = TEST_DIR.parent
SCRIPTS = SKILL_DIR / "scripts"
sys.path.insert(0, str(TEST_DIR))
sys.path.insert(0, str(SCRIPTS))

from common import read_json, sha256_file, write_json  # noqa: E402
from create_fixtures import create_all  # noqa: E402
from render_document import render_selected  # noqa: E402
from validate_worker_results import validate as validate_workers  # noqa: E402


class PipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="doc2md-test-")
        self.root = Path(self.temporary.name)
        self.fixtures = self.root / "fixtures"
        self.output = self.root / "output"
        create_all(self.fixtures)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def prepare(self, name: str) -> dict[str, object]:
        source = self.fixtures / name
        subprocess.run([sys.executable, str(SCRIPTS / "prepare_document.py"), str(source), "--output-root", str(self.output)], check=True, stdout=subprocess.PIPE)
        manifest_path = next(self.output.glob(f"*-{source.suffix.lstrip('.')} /document.manifest.json".replace(" ", "")), None)
        if manifest_path is None:
            manifest_path = self.output / f"{source.stem}-{source.suffix.lstrip('.')}" / "document.manifest.json"
        return read_json(manifest_path)

    def test_office_adapters_emit_v2_units_and_dual_outputs(self) -> None:
        for name in ("fixture.docx", "fixture.pptx", "fixture.xlsx"):
            with self.subTest(name=name):
                manifest = self.prepare(name)
                self.assertEqual(manifest["schema_version"], 2)
                self.assertTrue(manifest["source_units"])
                self.assertTrue(Path(manifest["artifacts"]["reviewed_markdown"]).is_file())
                self.assertTrue(Path(manifest["artifacts"]["agent_markdown"]).is_file())
        workbook = self.prepare("fixture.xlsx")
        evidence = "\n".join(Path(path).read_text(encoding="utf-8") for unit in workbook["source_units"] for path in unit["structural_evidence"])
        self.assertIn("Formula: =B2*2", evidence)
        self.assertIn("Displayed value: [unavailable]", evidence)
        self.assertEqual(workbook["hidden_inventory"]["sheets"], ["Hidden Inputs"])
        self.assertEqual(workbook["hidden_inventory"]["rows"]["Visible Data"], [7])
        self.assertEqual(workbook["hidden_inventory"]["columns"]["Visible Data"], ["Q"])
        reviewed = Path(workbook["artifacts"]["reviewed_markdown"]).read_text(encoding="utf-8")
        self.assertNotIn("Hidden by default", reviewed)
        self.assertNotIn("Item 6", reviewed)
        self.assertNotIn("Wide 13", reviewed)
        docx = self.prepare("fixture.docx")
        docx_image = next(item for item in docx["object_inventory"] if item["kind"] == "image")
        self.assertNotEqual(docx_image["locator_id"], docx["source_units"][0]["locator_id"])
        workbook_objects = workbook["object_inventory"]
        self.assertEqual({item["anchor"] for item in workbook_objects}, {"F10", "J10"})
        self.assertTrue(all(any(unit["locator_id"] == item["locator_id"] and item["object_id"] in unit["object_ids"] for unit in workbook["source_units"]) for item in workbook_objects))

    def test_experimental_xls_fixture_preserves_scope_and_values(self) -> None:
        source = TEST_DIR / "fixtures" / "fixture.xls"
        subprocess.run([sys.executable, str(SCRIPTS / "prepare_document.py"), str(source), "--output-root", str(self.output)], check=True, stdout=subprocess.PIPE)
        manifest = read_json(self.output / "fixture-xls" / "document.manifest.json")
        self.assertEqual(manifest["source"]["support_level"], "experimental")
        self.assertEqual(manifest["hidden_inventory"]["sheets"], ["Hidden Inputs"])
        self.assertTrue(manifest["source_units"])
        reviewed = Path(manifest["artifacts"]["reviewed_markdown"]).read_text(encoding="utf-8")
        self.assertNotIn("Hidden by default", reviewed)

    def test_dual_validation_passes_complete_synthetic_contract(self) -> None:
        manifest = self.prepare("fixture.pptx")
        artifact_dir = Path(manifest["artifacts"]["directory"])
        manifest["review"] = {"visual_route": "native", "visual_coverage": "complete"}
        evidence = artifact_dir / "synthetic-visual.png"
        evidence.write_bytes(b"synthetic visual evidence")
        for unit in manifest["source_units"]:
            if unit.get("in_scope", True):
                unit["visual_evidence"] = [str(evidence)]
        write_json(artifact_dir / "document.manifest.json", manifest)
        locators = [unit["locator_id"] for unit in manifest["source_units"] if unit.get("in_scope", True)]
        objects = [item for item in manifest["object_inventory"] if item.get("meaningful", True) and item.get("visible", True) and item.get("kind") in {"image", "picture", "chart", "diagram", "group"}]
        reviewed_lines = ["# Synthetic reviewed"]
        agent_lines = ["# Synthetic reviewed"]
        for locator in locators:
            reviewed_lines.extend([f"<!-- source-locator: {locator} -->", "Verified content."])
            agent_lines.extend([f"<!-- source-locator: {locator} -->", "Verified content."])
        for unit in manifest["source_units"]:
            if unit.get("in_scope", True) and unit.get("speaker_notes"):
                agent_lines.extend([
                    f"<!-- source-kind: speaker-notes; locator: {unit['locator_id']} -->",
                    "<details><summary>Speaker notes</summary>",
                    unit["speaker_notes"],
                    "</details>",
                ])
        for item in objects:
            reviewed_lines.append(f"<!-- asset-id: {item['object_id']} -->")
            agent_lines.extend([
                f"<!-- asset-id: {item['object_id']} -->",
                f"<!-- agent-representation: {item['object_id']}; kind: structured-description; evidence: structural+visual -->",
                "Source-grounded description.",
            ])
        reviewed = artifact_dir / "test.reviewed.md"
        agent = artifact_dir / "test.agent.md"
        reviewed.write_text("\n\n".join(reviewed_lines) + "\n", encoding="utf-8")
        agent.write_text("\n\n".join(agent_lines) + "\n", encoding="utf-8")
        independent = artifact_dir / "independent.json"
        write_json(independent, {"schema_version": 2, "reviewed_status": "passed", "agent_status": "passed", "source_locators_inspected": locators, "findings": []})
        qa = artifact_dir / "test.qa.json"
        completed = subprocess.run(
            [sys.executable, str(SCRIPTS / "validate_output.py"), "--manifest", str(artifact_dir / "document.manifest.json"), "--reviewed", str(reviewed), "--agent", str(agent), "--independent-review", str(independent), "--output-json", str(qa), "--output-md", str(artifact_dir / "test.qa.md")],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(read_json(qa)["status"], "passed")

    def test_agent_markdown_is_derived_from_reviewed_object_inventory(self) -> None:
        manifest = self.prepare("fixture.docx")
        reviewed = Path(manifest["artifacts"]["reviewed_markdown"])
        locators = [unit["locator_id"] for unit in manifest["source_units"] if unit.get("in_scope", True)]
        objects_path = Path(manifest["artifacts"]["agent_objects"])
        objects = read_json(objects_path)
        lines = ["# Derived fixture"] + [f"<!-- source-locator: {locator} -->\n\nVerified block." for locator in locators]
        for item in objects["objects"]:
            lines.append(f"<!-- asset-id: {item['object_id']} -->\n\n![Fixture](fixture.png)")
            item["agent_representation"] = {
                "kind": "asset-description",
                "markdown": "A one-pixel synthetic fixture image.",
                "evidence": ["structural", "visual"],
            }
        reviewed.write_text("\n\n".join(lines) + "\n", encoding="utf-8")
        objects["reviewed_sha256"] = sha256_file(reviewed)
        write_json(objects_path, objects)
        agent = Path(manifest["artifacts"]["agent_markdown"])
        completed = subprocess.run(
            [sys.executable, str(SCRIPTS / "derive_agent_markdown.py"), "--reviewed", str(reviewed), "--objects", str(objects_path), "--output", str(agent)],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        derived = agent.read_text(encoding="utf-8")
        self.assertEqual(derived.count("<!-- agent-representation:"), len(objects["objects"]))

    def test_agent_derivation_includes_explicitly_scoped_hidden_objects(self) -> None:
        source = self.fixtures / "fixture.pptx"
        subprocess.run(
            [sys.executable, str(SCRIPTS / "prepare_document.py"), str(source), "--output-root", str(self.output), "--include-hidden"],
            check=True,
            stdout=subprocess.PIPE,
        )
        manifest = read_json(self.output / "fixture-pptx" / "document.manifest.json")
        reviewed = Path(manifest["artifacts"]["reviewed_markdown"])
        objects_path = Path(manifest["artifacts"]["agent_objects"])
        inventory = read_json(objects_path)
        hidden_objects = [item for item in inventory["objects"] if item.get("in_scope") and not item.get("visible")]
        self.assertTrue(hidden_objects)
        lines = ["# Hidden-scope fixture"] + [f"<!-- source-locator: {unit['locator_id']} -->\n\nVerified." for unit in manifest["source_units"] if unit.get("in_scope", True)]
        for item in inventory["objects"]:
            lines.append(f"<!-- asset-id: {item['object_id']} -->")
            item["agent_representation"] = {"kind": "structured-description", "markdown": "Explicitly scoped source object.", "evidence": ["structural", "visual"]}
        reviewed.write_text("\n\n".join(lines) + "\n", encoding="utf-8")
        inventory["reviewed_sha256"] = sha256_file(reviewed)
        write_json(objects_path, inventory)
        completed = subprocess.run(
            [sys.executable, str(SCRIPTS / "derive_agent_markdown.py"), "--reviewed", str(reviewed), "--objects", str(objects_path), "--output", str(manifest["artifacts"]["agent_markdown"])],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        derived = Path(manifest["artifacts"]["agent_markdown"]).read_text(encoding="utf-8")
        for item in hidden_objects:
            self.assertIn(f"<!-- agent-representation: {item['object_id']};", derived)

    def test_worker_needs_review_propagates_without_explicit_gap(self) -> None:
        units = self.root / "units.json"
        results = self.root / "results"
        results.mkdir()
        write_json(
            units,
            {
                "schema_version": 2,
                "source_sha256": "abc",
                "selected_locator_ids": ["pptx:slide:1"],
                "units": [{"unit_id": "locators-0001-0001", "owned_locator_ids": ["pptx:slide:1"], "agent_object_ids": []}],
            },
        )
        write_json(
            results / "locators-0001-0001.json",
            {
                "schema_version": 2,
                "unit_id": "locators-0001-0001",
                "source_sha256": "abc",
                "owned_locator_ids": ["pptx:slide:1"],
                "status": "needs-review",
                "source_results": [{"locator_id": "pptx:slide:1", "status": "needs-review", "evidence_gaps": [], "agent_representations": []}],
            },
        )
        self.assertEqual(validate_workers(units, results)["status"], "needs-review")

    def test_auto_renderer_falls_back_after_discovered_backend_failure(self) -> None:
        source = self.fixtures / "fixture.docx"
        with patch("render_document.backend_available", return_value=True), patch("render_document.render_com", side_effect=RuntimeError("COM failed")), patch("render_document.render_libreoffice", return_value={"backend": "libreoffice", "backend_version": "test", "kind": "pages", "pages": []}):
            backend, _, attempts = render_selected(source, "docx", self.root / "render", "auto", 150)
        self.assertEqual(backend, "libreoffice")
        self.assertEqual([item["status"] for item in attempts], ["failed", "failed", "passed"])

    def test_preflight_finds_dependency_python_when_current_interpreter_is_isolated(self) -> None:
        environment = os.environ.copy()
        environment["DOC2MD_PYTHON"] = sys.executable
        completed = subprocess.run(
            [sys.executable, "-S", str(SCRIPTS / "preflight.py"), "--input", str(self.fixtures / "fixture.docx"), "--backend", "none", "--skip-render-probe"],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=environment,
        )
        payload = json.loads(completed.stdout)
        self.assertTrue(payload["structural_ready"], completed.stdout + completed.stderr)
        self.assertEqual(Path(payload["dependency_python"]).resolve(), Path(sys.executable).resolve())
        self.assertTrue(payload["modules"]["markitdown"])

    def test_prepare_document_hands_off_to_dependency_python(self) -> None:
        environment = os.environ.copy()
        environment["DOC2MD_PYTHON"] = sys.executable
        output = self.root / "runtime-handoff"
        completed = subprocess.run(
            [sys.executable, "-S", str(SCRIPTS / "prepare_document.py"), str(self.fixtures / "fixture.docx"), "--output-root", str(output)],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=environment,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        manifest = read_json(output / "fixture-docx" / "document.manifest.json")
        self.assertEqual(manifest["source"]["format"], "docx")
        self.assertTrue(Path(manifest["artifacts"]["raw_markdown"]).is_file())

    def test_unselected_visual_route_caps_v2_validation(self) -> None:
        manifest = self.prepare("fixture.docx")
        artifact_dir = Path(manifest["artifacts"]["directory"])
        locators = [unit["locator_id"] for unit in manifest["source_units"] if unit.get("in_scope", True)]
        text = "# Structural only\n\n" + "\n\n".join(f"<!-- source-locator: {locator} -->\n\nText" for locator in locators)
        reviewed = artifact_dir / "structural.reviewed.md"
        agent = artifact_dir / "structural.agent.md"
        reviewed.write_text(text, encoding="utf-8")
        agent.write_text(text, encoding="utf-8")
        independent = artifact_dir / "structural.independent.json"
        write_json(independent, {"reviewed_status": "passed", "agent_status": "passed", "source_locators_inspected": locators, "findings": []})
        qa = artifact_dir / "structural.qa.json"
        completed = subprocess.run(
            [sys.executable, str(SCRIPTS / "validate_output.py"), "--manifest", str(artifact_dir / "document.manifest.json"), "--reviewed", str(reviewed), "--agent", str(agent), "--independent-review", str(independent), "--output-json", str(qa), "--output-md", str(artifact_dir / "structural.qa.md")],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(completed.returncode, 2, completed.stderr)
        self.assertEqual(read_json(qa)["status"], "needs-review")

    def test_pdf_preparation_creates_dual_artifacts_without_changing_v1_schema(self) -> None:
        from pypdf import PdfWriter

        source = self.fixtures / "fixture.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        with source.open("wb") as stream:
            writer.write(stream)
        completed = subprocess.run(
            [sys.executable, str(SCRIPTS / "prepare_document.py"), str(source), "--output-root", str(self.output)],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        manifest = read_json(self.output / "fixture" / "document.manifest.json")
        self.assertEqual(manifest["schema_version"], 1)
        self.assertTrue(Path(manifest["artifacts"]["agent_markdown"]).is_file())
        self.assertTrue(Path(manifest["artifacts"]["agent_objects"]).is_file())
        manifest_path = self.output / "fixture" / "document.manifest.json"
        subprocess.run(
            [sys.executable, str(SCRIPTS / "build_review_units.py"), "--manifest", str(manifest_path), "--visual-route", "none"],
            check=True,
            stdout=subprocess.PIPE,
        )
        updated = read_json(manifest_path)
        self.assertEqual(updated["review"], {"visual_route": "none", "visual_coverage": "none"})
        units = read_json(Path(updated["work"]["review_units"]) / "units.json")
        self.assertEqual(units["units"][0]["page_images"], [])

    def test_pdf_none_route_caps_dual_status_and_object_ids_are_validated(self) -> None:
        from pypdf import PdfWriter

        source = self.fixtures / "pdf-contract.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        with source.open("wb") as stream:
            writer.write(stream)
        subprocess.run(
            [sys.executable, str(SCRIPTS / "prepare_document.py"), str(source), "--output-root", str(self.output)],
            check=True,
            stdout=subprocess.PIPE,
        )
        artifact_dir = self.output / "pdf-contract"
        manifest_path = artifact_dir / "document.manifest.json"
        manifest = read_json(manifest_path)
        reviewed = Path(manifest["artifacts"]["reviewed_markdown"])
        agent = Path(manifest["artifacts"]["agent_markdown"])
        reviewed.write_text("# PDF\n\n<!-- source-page: 1 -->\n\n<!-- asset-id: pdf:asset:0001 -->\n", encoding="utf-8")
        agent.write_text("# PDF\n\n<!-- source-page: 1 -->\n\n<!-- asset-id: pdf:asset:0001 -->\n\n<!-- agent-representation: pdf:asset:wrong; kind: structured-description; evidence: reviewed+visual -->\n\nDescription.\n", encoding="utf-8")
        objects_path = Path(manifest["artifacts"]["agent_objects"])
        write_json(objects_path, {"schema_version": 1, "source_sha256": manifest["source"]["sha256"], "reviewed_sha256": sha256_file(reviewed), "speaker_notes": [], "objects": [{"object_id": "pdf:asset:0001", "meaningful": True, "visible": True, "in_scope": True}]})
        independent = artifact_dir / "pdf.independent.json"
        write_json(independent, {"status": "passed", "agent_status": "passed", "pages_visually_inspected": 1, "findings": [], "evidence_gaps": []})
        manifest["review"] = {"visual_route": "none", "visual_coverage": "none"}
        write_json(manifest_path, manifest)
        qa = artifact_dir / "pdf.qa.json"
        completed = subprocess.run(
            [sys.executable, str(SCRIPTS / "validate_output.py"), "--manifest", str(manifest_path), "--reviewed", str(reviewed), "--agent", str(agent), "--independent-review", str(independent), "--output-json", str(qa), "--output-md", str(artifact_dir / "pdf.qa.md")],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(completed.returncode, 1, completed.stderr)
        report = read_json(qa)
        self.assertEqual(report["reviewed_status"], "needs-review")
        self.assertEqual(report["agent_status"], "failed")

    def test_duplicate_source_locator_fails_v2_validation(self) -> None:
        manifest = self.prepare("fixture.docx")
        artifact_dir = Path(manifest["artifacts"]["directory"])
        locators = [unit["locator_id"] for unit in manifest["source_units"] if unit.get("in_scope", True)]
        duplicate = locators + [locators[-1]]
        reviewed = artifact_dir / "duplicate.reviewed.md"
        agent = artifact_dir / "duplicate.agent.md"
        text = "# Duplicate\n\n" + "\n\n".join(f"<!-- source-locator: {locator} -->\n\nText" for locator in duplicate)
        reviewed.write_text(text, encoding="utf-8")
        agent.write_text(text, encoding="utf-8")
        independent = artifact_dir / "duplicate.independent.json"
        write_json(independent, {"reviewed_status": "passed", "agent_status": "passed", "source_locators_inspected": locators, "findings": []})
        completed = subprocess.run(
            [sys.executable, str(SCRIPTS / "validate_output.py"), "--manifest", str(artifact_dir / "document.manifest.json"), "--reviewed", str(reviewed), "--agent", str(agent), "--independent-review", str(independent), "--output-json", str(artifact_dir / "duplicate.qa.json"), "--output-md", str(artifact_dir / "duplicate.qa.md")],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.assertEqual(completed.returncode, 1)


if __name__ == "__main__":
    unittest.main()
