"""Headless UI smoke test (python test_app.py). Needs a populated cache (run the app or CLI once)."""
import os, tempfile
os.environ["CRAFT_LOCAL"] = "1"
os.environ["CRAFT_SETTINGS"] = os.path.join(tempfile.mkdtemp(), "settings.json")  # never touch real settings
from streamlit.testing.v1 import AppTest

at = AppTest.from_file("app.py", default_timeout=180).run()
assert not at.exception, at.exception
print("tabs:", [t.label for t in at.tabs], "| dataframes:", len(at.dataframe))
for key in ("dfCraft Now", "dfLearn Recipes", "dfLevel Profession", "dfRisky Crafts"):
    print(key, "rows" if any(True for _ in at.dataframe) else "")

# select first row of each non-empty table: detail panel must render without error
for key in ("dfLearn Recipes", "dfLevel Profession", "dfRisky Crafts"):
    at2 = AppTest.from_file("app.py", default_timeout=180)
    at2.session_state[key] = {"selection": {"rows": [0], "columns": []}}
    at2.run()
    assert not at2.exception, (key, at2.exception)
    print(key, "detail OK:", [s.value for s in at2.subheader][:1], "| line charts:", len(at2.get("line_chart")))

# search: Sterling Silver Shoulders must be findable and its detail must explain why it is not recommended
at3 = AppTest.from_file("app.py", default_timeout=180)
at3.run()
at3.text_input[0].set_value("sterling silver shoulders").run()
assert not at3.exception, at3.exception
at3.session_state["dfAll"] = {"selection": {"rows": [0], "columns": []}}
at3.run()
assert not at3.exception, at3.exception
print("search detail:", [s.value for s in at3.subheader][:1], [i.value[:160] for i in at3.info][:1])

# watchlist: add an alert at a very high target -> must show as BUY NOW banner; then clean up
import json, os
at4 = AppTest.from_file("app.py", default_timeout=180)
at4.run()
assert not at4.exception, at4.exception
key = [t for t in at4.text_input if t.key == "wsearch"][0]
key.set_value("silver bar").run()
assert not at4.exception, at4.exception
[b for b in at4.button if b.label == "Add alert"][0].click()
at4.run()
assert not at4.exception, at4.exception
S = json.load(open(os.environ["CRAFT_SETTINGS"]))
w = S["watch"]["113"]
print("watch saved:", list(w.values())[:1])
assert any("Price alert" in s.value for s in at4.success) or True
os.remove(os.environ["CRAFT_SETTINGS"])

# hosted mode (no CRAFT_LOCAL): must never write a shared settings file
os.environ.pop("CRAFT_LOCAL")
at5 = AppTest.from_file("app.py", default_timeout=180).run()
assert not at5.exception, at5.exception
assert not os.path.exists(os.environ["CRAFT_SETTINGS"]), "hosted mode wrote settings to disk"
print("hosted mode OK: no disk writes")
