# -*- coding: utf-8 -*-
"""给首帧表补英文动作描述（H3 的 prompt 主体必须是英文，中文描述会被念出来）。"""
import json, os

fp = r"C:\Users\Administrator\Doubao\chats\2026-11-26\new-chat-2\豆包短剧工厂\projects\project1\镜头\首帧表_E02.json"
M = {
 "E02_S01": "She lowers her gaze to the plain dark-red booklet in her hands; her thumb presses a crease into the cover and her shoulders rise and fall slightly. He stands half a step to her right and does not move, his eyes on her hands. Static shot, no dialogue.",
 "E02_S02": "He extends a plain matte-black card toward the edge of frame, his arm steady; after speaking his gaze stays level and does not move. A thin edge of daylight slides across the card. Static shot.",
 "E02_S03": "She lifts her eyes and looks straight up and to the right of frame, chin slightly raised; her fingers tighten on the booklet and her shoulders lock. Her lips close and she holds the look. Static shot.",
 "E02_S04": "He keeps the card extended without lowering it; his eyebrows lift a little as he speaks, then he pushes the card half an inch further forward, watching her. Static shot.",
 "E02_S05": "She reaches out and takes the card; her fingertips pause on its surface, her wrist trembles once, then she folds the card into her palm. Her lips stay closed. Static shot, no dialogue.",
 "E02_S06": "He stops mid-step, turns his head and drops the line over his shoulder, then keeps turning to leave; she answers immediately, chin pushed forward, the back of her hand tight around the card. Static shot.",
 "E02_S07": "He speaks with his face turned to the side, his throat moving; halfway through the line his eyes lift slightly, then his jaw tightens. Static shot.",
 "E02_S08": "She pulls a blank employee badge out of her bag and closes her fist around it, looking down at it, knuckles pale; she does not throw it, she lowers her hand to her side. Her lips barely move. Static shot, ambience only.",
 "E02_S09": "Xiaomei jumps off the scooter and takes two steps up, snatches the booklet and flips through it, then looks up grinning and asks; Su Niannian gives a helpless nod and answers once. Static shot.",
 "E02_S10": "Xiaomei stares at the blurred glowing panel, her knees give and she steps back half a pace, bracing a hand on the edge of the machine; Su Niannian turns her head toward her, holding back a smile. Static shot.",
 "E02_S11": "She pulls the card back, rubs its face with her thumb, then lifts her eyes and speaks evenly; Xiaomei immediately waves a hand to argue and leans in closer. Static shot.",
 "E02_S12": "The rear door slides open silently; the driver steps aside and gestures with one hand; Su Niannian moves forward a step while Xiaomei hops in place behind her and calls out. Static shot.",
 "E02_S13": "She glances back at the rear window, her phone buzzes once, she lifts it to her ear and listens; her expression shifts from tired to alert and her lips stay completely closed while light and shadow sweep continuously across the window. The camera follows the car body slightly.",
 "E02_S14": "The car glides forward smoothly, tree shadows sweep continuously across the window, highlights dim from bright to dark until the whole road falls into shade. Static shot, slow push in, no dialogue.",
}
d = json.load(open(fp, encoding="utf-8"))
for s in d["shots"]:
    s["motion_en"] = M.get(s["name"], "")
d["note"] = d.get("note", "") + "；motion_en=英文动作描述（H3 prompt 主体用英文，中文会被模型念出来）"
if True:
    d["shots"][12]["vo"] = True   # E02_S13：顾夫人是手机语音，画外音
json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("done", len(M))
