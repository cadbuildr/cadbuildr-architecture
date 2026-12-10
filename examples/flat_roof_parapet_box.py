"""Single-storey flat-roofed box with a parapet, to UK rules.

The deck falls 1:40 north (the BS 6229 design fall, so the finished fall
stays >= 1:80 [S116][S117]) under a membrane; the parapet stands 1100 mm
above the deck's high edge, the Approved Document K guard height for a
roof edge people reach [S2]. ``check()`` reports both.

Run: python flat_roof_parapet_box.py  (or Play in the CADbuildr Prototype)
"""

from cadbuildr.foundation import show
from cadbuildr.architecture import Building

box = Building(
    width=10000,
    depth=8000,
    storeys=1,
    roof="flat",
    parapet=1100,
    stair=False,
    code="UK",
    name="flat_box",
)

if __name__ == "__main__":
    for f in box.check():
        print(f)
    show(box)
