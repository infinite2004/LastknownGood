"""Build a minimal dependency-free local VSIX, without installing it."""
import argparse
import json
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parent
manifest = json.loads((root / "package.json").read_text())
parser = argparse.ArgumentParser()
parser.add_argument("output", type=Path)
args = parser.parse_args()
version = escape(manifest["version"])
name = escape(manifest["name"])
publisher = escape(manifest["publisher"])
content_types = '''<?xml version="1.0" encoding="utf-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="json" ContentType="application/json"/>
<Default Extension="js" ContentType="application/javascript"/>
<Default Extension="svg" ContentType="image/svg+xml"/>
<Default Extension="md" ContentType="text/plain"/>
<Default Extension="txt" ContentType="text/plain"/>
<Default Extension="vsixmanifest" ContentType="text/xml"/>
</Types>'''
vsix_manifest = f'''<?xml version="1.0" encoding="utf-8"?>
<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">
<Metadata><Identity Language="en-US" Id="{name}" Version="{version}" Publisher="{publisher}"/>
<DisplayName>LastKnownGood Bench</DisplayName><Description>Local Arduino bench context</Description>
<Categories>Other</Categories><Properties><Property Id="Microsoft.VisualStudio.Code.Engine" Value="^1.78.0"/></Properties></Metadata>
<Installation><InstallationTarget Id="Microsoft.VisualStudio.Code"/></Installation>
<Dependencies/><Assets><Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/></Assets>
</PackageManifest>'''
with ZipFile(args.output, "x", ZIP_DEFLATED) as package:
    package.writestr("[Content_Types].xml", content_types)
    package.writestr("extension.vsixmanifest", vsix_manifest)
    for filename in ("package.json", "extension.js", "context.js", "diagnostic.js", "bench.svg", "README.md"):
        package.write(root / filename, f"extension/{filename}")
    package.write(root.parents[1] / "LICENSE", "extension/LICENSE.txt")
print(args.output)
