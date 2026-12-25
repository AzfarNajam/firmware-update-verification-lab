"""Recreate the one-page example incident from the recorded UART timestamps."""
import json
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor

root = Path(__file__).resolve().parents[1]
study = root / "evidence/study-01"
out = root / "output/pdf"
out.mkdir(parents=True, exist_ok=True)
rec = next(r for r in map(json.loads, (study / "inventory.jsonl").read_text().splitlines()) if r["id"] == "main-18")
events = [s for s in (study / "logs/main-18.log").read_text().splitlines() if s.startswith("LAB ")]
times = rec["events_ms"]
assert len(events) == len(times) and "count=18" in events[9] and "count=100" in events[-1]
doc = canvas.Canvas(str(out / "incident-timeline.pdf"), pagesize=(595,842))
doc.setTitle("Counting defect | ESP32-C3 incident timeline")
doc.setAuthor("Firmware Update Verification Lab")
navy, teal, gray, white = "#102C3F", "#00766F", "#425D6B", "#FFFFFF"
def box(x,y,w,h,c):
    doc.setFillColor(HexColor(c))
    doc.rect(x,842-y-h,w,h,fill=1,stroke=0)
def text(x,y,msg,size=11,face="Helvetica",c=navy):
    assert x+doc.stringWidth(msg,face,size) <= 563, msg
    doc.setFillColor(HexColor(c))
    doc.setFont(face,size)
    doc.drawString(x,842-y,msg)

box(0,0,595,172,navy)
text(38,35,"INCIDENT REVIEW    /    SIMULATED ESP32-C3    /    MAIN-18",10,"Helvetica-Bold","#79E0CB")
text(36,83,"A signed update lost readings",30,"Helvetica-Bold",white)
text(38,118,"The candidate passed signature verification but counted 18 of 20 test pulses.",12,"Helvetica",white)
text(38,138,"The device returned to release A and counted all 100 service pulses.",12,"Helvetica",white)
text(38,207,"FIRST SERVICE WINDOW",10,"Helvetica-Bold",teal)
for x,title,value in [(38,"Immediate confirmation","90 / 100"),(222,"Health gate","100 / 100"),(400,"Time to correct total","1.545 s")]:
    text(x,244,value,23,"Helvetica-Bold")
    text(x,264,title,10,"Helvetica",gray)
box(38,286,519,1,"#CCE0E4")
text(38,314,"ELAPSED",9,"Helvetica-Bold",teal)
text(151,314,"OBSERVED SEQUENCE    /    P1 HEALTH GATE",9,"Helvetica-Bold",teal)
items = [
    (4,"A starts selection","The confirmed app in ota_0 requests the preloaded candidate in ota_1."),
    (5,"Selection succeeds","The device verifies the signed candidate and accepts the boot request."),
    (7,"B starts its trial boot","The new application reports pending verification and security version 1."),
    (9,"The counter fails its diagnostic","The isolated test takes 435 microseconds and misses two pulses."),
    (10,"B requests rollback","The previous release is still eligible. The emulator restarts."),
    (12,"A returns in ota_0","The running application reports valid state and security floor 1."),
    (16,"The observer verifies service","A reports 100 readings. The independent fast3 trace contains 100 events.")]
box(123,337,1,307,"#AED8D2")
for j,(idx,title,line) in enumerate(items):
    y=344+j*50
    text(38,y,f"+{times[idx]-times[4]:,.0f} ms",10,"Helvetica-Bold",gray)
    doc.setFillColor(HexColor(teal))
    doc.circle(123.5,842-y+4,4,fill=1,stroke=0)
    text(151,y,title,12,"Helvetica-Bold")
    text(151,y+17,line,10,"Helvetica",gray)
box(38,695,519,77,"#E7F5F1")
text(51,718,"Operator action",12,"Helvetica-Bold",teal)
text(51,738,"Hold release B. Review repeated reversions by build and verify live counts after recovery.",10)
text(51,754,"A separate delayed defect passed this check and still lost five readings per 100.",10)
text(38,799,"Source d2c8346    /    main-17 and main-18    /    Synthetic events only    /    No customer data",9,"Helvetica",gray)
text(38,815,"Host times include QEMU restarts and UART polling. They do not predict physical board timing.",9,"Helvetica",gray)
doc.save()

