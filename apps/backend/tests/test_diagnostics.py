import json
import zipfile

from app.core.config import get_settings


def test_diagnostics_bundle_is_bounded_redacted_and_excludes_project_data(client, project):
    settings = get_settings()
    log = settings.data_dir / "logs" / "backend.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    fake_key = "sk-ant-" + "x" * 32
    log.write_text(f"provider key={fake_key}\nnormal startup detail\n", encoding="utf-8")
    private = settings.data_dir / "projects" / str(project["id"]) / "evidence" / "private.txt"
    private.parent.mkdir(parents=True, exist_ok=True)
    private.write_text("private project evidence", encoding="utf-8")

    response = client.post("/api/v1/diagnostics")
    assert response.status_code == 201, response.text
    body = response.json()
    archive_path = settings.data_dir / "exports" / body["filename"]
    with zipfile.ZipFile(archive_path) as archive:
        assert set(archive.namelist()) == {"manifest.json", "diagnostics.json", "redacted-backend-log-tail.txt"}
        manifest = json.loads(archive.read("manifest.json"))
        contents = archive.read("redacted-backend-log-tail.txt").decode()
        assert manifest["review_required_before_sharing"] is True
        assert fake_key not in contents and "[REDACTED]" in contents
        assert "private project evidence" not in contents

    download = client.get(f"/api/v1/diagnostics/{body['filename']}/download")
    assert download.status_code == 200
