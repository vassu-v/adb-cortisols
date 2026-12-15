"""Append a dex to an APK as the next classesN.dex (before zipalign + signing)."""
import re
import sys
import zipfile

apk, dex = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(apk) as z:
    nums = [int(m.group(1) or 1) for n in z.namelist() if (m := re.fullmatch(r"classes(\d*)\.dex", n))]
if sorted(nums) != list(range(1, len(nums) + 1)):
    sys.exit(f"unexpected dex numbering: {sorted(nums)}")
name = f"classes{len(nums) + 1}.dex"
data = open(dex, "rb").read()
if b"Lapp/tubeclean/StreamSpoof;" not in data:
    sys.exit("extension dex does not contain app.tubeclean.StreamSpoof")
with zipfile.ZipFile(apk, "a", compression=zipfile.ZIP_DEFLATED) as z:
    z.writestr(name, data)
print(f"added {dex} as {name} ({len(data)} bytes)")
