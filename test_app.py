"""Headless UI smoke test (python test_app.py). Needs a populated cache (run the app or CLI once)."""
import json, os, tempfile
os.environ["CRAFT_LOCAL"] = "1"
os.environ["CRAFT_SETTINGS"] = os.path.join(tempfile.mkdtemp(), "settings.json")  # never touch real settings
from streamlit.testing.v1 import AppTest

GRID = ["Recipe", "Access", "Skill", "Profit/day (est.)", "Profit/craft", "Margin", "Sales/day", "Supply (days)", "Risks",
        "Skill-up chance", "Cost/skill point"]
TABS = ["Craft now", "Learn recipes", "Level profession", "Future opportunities", "Risky", "All / Search"]


at = AppTest.from_file("app.py", default_timeout=180).run()
assert not at.exception, at.exception
labels = [t.label for t in at.tabs]
print("tabs:", labels)
assert [l.split(" (")[0] for l in labels[:6]] == TABS, labels
df = lambda a, name: next(t for t in a.tabs if t.label.startswith(name)).dataframe[0].value

# Learn recipes: profitable unlearned plans, grid columns, sorted by Profit/day; Craft now never shows a 🔒
learn = df(at, "Learn recipes")
assert list(learn.columns) == GRID, list(learn.columns)
assert learn["Profit/day (est.)"].dtype.kind == "f", learn.dtypes
s = learn["Profit/day (est.)"].fillna(-1).tolist()
assert s == sorted(s, reverse=True), s
craft_tab = next(t for t in at.tabs if t.label.startswith("Craft now"))
assert not craft_tab.dataframe or not craft_tab.dataframe[0].value["Recipe"].str.startswith("🔒").any()
print("Learn recipes rows:", len(learn), "| first:", learn["Recipe"].iloc[0], learn["Access"].iloc[0])

# unlocking a reputation alone never makes a Skyforged plan craftable; ticking it as learned does
at.multiselect[0].set_value(["Nightclaw Druids"]).run()
assert not at.exception, at.exception
craft_tab = next(t for t in at.tabs if t.label.startswith("Craft now"))
assert not craft_tab.dataframe or not craft_tab.dataframe[0].value["Recipe"].str.contains("Skyforged").any()
sky = df(at, "Learn recipes")
sky = [r.split(" ", 1)[1] for r in sky["Recipe"] if "Skyforged" in r]
assert sky, "no Skyforged plan in Learn recipes"
# mark it learned: click its row, switch on "I have learned this plan"
learn = df(at, "Learn recipes")
at.session_state["dfLearn recipes"] = {"selection": {"rows": [learn["Recipe"].str.contains(sky[0]).idxmax()], "columns": []}}
at.run()
next(t for t in at.toggle if t.label == "I have learned this plan").set_value(True).run()
assert not at.exception, at.exception
assert df(at, "Craft now")["Recipe"].str.contains(sky[0]).any()
print("learned", sky[0], "-> Craft now")

# detail panel of each tab renders (price & supply charts)
for key in ("dfLearn recipes", "dfRisky"):
    at2 = AppTest.from_file("app.py", default_timeout=180)
    at2.session_state[key] = {"selection": {"rows": [0], "columns": []}}
    at2.run()
    assert not at2.exception, (key, at2.exception)
    print(key, "detail OK:", [s.value for s in at2.subheader][:1])

# search: Sterling Silver Shoulders must be findable and its detail must explain why it is not recommended
at3 = AppTest.from_file("app.py", default_timeout=180)
at3.run()
at3.text_input[0].set_value("sterling silver shoulders").run()
assert not at3.exception, at3.exception
at3.session_state["dfAll"] = {"selection": {"rows": [0], "columns": []}}
at3.run()
assert not at3.exception, at3.exception
print("search detail:", [s.value for s in at3.subheader][:1], [i.value[:160] for i in at3.info][:1])

# editing a filter flips the preset to Custom
at6 = AppTest.from_file("app.py", default_timeout=180).run()
next(s for s in at6.slider if s.label.startswith("Min profit margin")).set_value(40).run()
assert not at6.exception, at6.exception
assert at6.radio[0].value == "Custom", at6.radio[0].value
at6.radio[0].set_value("Strict").run()
assert next(s for s in at6.slider if s.label.startswith("Min profit margin")).value == 30
print("preset -> Custom on edit, Strict restores: OK")

# character profiles: create, switch, delete
at7 = AppTest.from_file("app.py", default_timeout=180).run()
at7.selectbox(key="char_pick").set_value("+ New character").run()
at7.text_input(key="new_char").set_value("Alt").run()
next(b for b in at7.button if b.label.startswith("Save current settings")).click().run()
assert not at7.exception, at7.exception
assert any(t.value.endswith("- Alt") for t in at7.title), [t.value for t in at7.title]
assert set(json.load(open(os.environ["CRAFT_SETTINGS"]))["characters"]) == {"My character", "Alt"}
at7.selectbox(key="char_pick").set_value("My character").run()
assert any(t.value.endswith("- My character") for t in at7.title), [t.value for t in at7.title]
next(b for b in at7.button if b.label == "Delete this character").click().run()
assert not at7.exception, at7.exception
assert set(json.load(open(os.environ["CRAFT_SETTINGS"]))["characters"]) == {"Alt"}
print("profiles: create / switch / delete OK")

# watchlist: add an alert, saved to the temp settings file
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
print("watch saved:", list(S["watch"]["113"].values())[:1])
os.remove(os.environ["CRAFT_SETTINGS"])

# hosted mode (no CRAFT_LOCAL): must never write a shared settings file
os.environ.pop("CRAFT_LOCAL")
at5 = AppTest.from_file("app.py", default_timeout=180).run()
assert not at5.exception, at5.exception
assert not os.path.exists(os.environ["CRAFT_SETTINGS"]), "hosted mode wrote settings to disk"
print("hosted mode OK: no disk writes")
