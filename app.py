"""
NT Crime Intelligence Dashboard (Plotly Dash)
Dark editorial theme | decision-led layout | Carto tile map.

    python prepare_data.py     # once -> crime_clean.parquet
    python app.py              # http://127.0.0.1:8050
"""
import dash
from dash import dcc, html, Input, Output, State
import plotly.graph_objects as go
import plotly.io as pio
import base64, json, os
import flask
import numpy as np
import pandas as pd

df = pd.read_parquet("crime_clean.parquet")

# What the data was built from (written by prepare_data.py). The dashboard
# states this on screen so its figures can be traced to the Kaggle release.
SRC = {}
if os.path.isfile("dashboard_source.json"):
    with open("dashboard_source.json") as _fh:
        SRC = json.load(_fh)

KAGGLE_URL = "https://www.kaggle.com/datasets/harshrastogiii/northern-territory-crime-statistics-2008-2026"
GITHUB_URL = "https://github.com/harshrastogii/nt-crime-dashboard"
FULL_MONTHS = ["January","February","March","April","May","June","July",
               "August","September","October","November","December"]
MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
CURRENT_ERA = "Current / SerPro"

# Months are handled as one integer index (year*12 + month-1) so a period is a
# simple range, whatever years it spans.
df["ym"] = df["Year"].astype(int) * 12 + df["Month number"].astype(int) - 1
FIRST, LAST = int(df["ym"].min()), int(df["ym"].max())
ALL_MONTHS = LAST - FIRST + 1
# First month recorded under SerPro (December 2023). Taken from the dataset's
# own Data era tag, so the dashboard follows the dataset if it ever changes.
CUT = int(df.loc[df["Data era"] == CURRENT_ERA, "ym"].min())
YEARS = sorted(int(y) for y in df["Year"].unique())

def ym_label(i, full=False):
    return f"{(FULL_MONTHS if full else MONTHS)[i % 12]} {i // 12}"

def window_months(lo, hi, months=None):
    """Every month index in the selected period, after the month filter."""
    return [m for m in range(lo, hi + 1) if not months or m % 12 + 1 in months]

def span(ms):
    """Short label for a set of month numbers, e.g. 'Jan–Aug'."""
    if len(ms) == 12: return "full year"
    if ms == list(range(ms[0], ms[-1] + 1)):
        return MONTHS[ms[0]-1] if len(ms) == 1 else f"{MONTHS[ms[0]-1]}–{MONTHS[ms[-1]-1]}"
    return ", ".join(MONTHS[m-1] for m in ms)

def compare_window(lo, hi, months=None):
    """Like-for-like year-on-year window: the latest year in the selection,
    using only the months of it that are selected, against the same months of
    the year before. Partial years (e.g. a January-August 2026) therefore
    compare fairly. Returns (y0, y1, month numbers, crosses_break) or None."""
    wm = window_months(lo, hi, months)
    if not wm: return None
    y1 = wm[-1] // 12
    ms = sorted(m % 12 + 1 for m in wm if m // 12 == y1)
    prev = [(y1 - 1) * 12 + m - 1 for m in ms]
    if any(p < lo for p in prev): return None
    both = prev + [y1 * 12 + m - 1 for m in ms]
    crosses = min(both) < CUT <= max(both)
    return y1 - 1, y1, ms, crosses

def _period_notes():
    """The data caveats as separate short points (easier to read on a phone)."""
    notes = [
        f"The series runs {ym_label(FIRST, True)} to {ym_label(LAST, True)} ({LAST - FIRST + 1} months).",
        f"NT Police changed recording systems between {ym_label(CUT - 1, True)} and {ym_label(CUT, True)} "
        "(PROMIS to SerPro), and the NT Government advises against comparing the two periods directly. "
        "The trend chart marks the change, its 12-month average restarts after it, and any comparison "
        f"that spans it is labelled indicative. {ym_label(CUT - 1, True)}, the cutover month, is provisional."]
    for y in YEARS:
        ms = sorted(int(m) for m in df.loc[df["Year"] == y, "Month number"].unique())
        if len(ms) < 12:
            notes.append(f"{y} is a partial year ({FULL_MONTHS[ms[0]-1]}–{FULL_MONTHS[ms[-1]-1]}); "
                         "year-on-year figures compare the same months of each year.")
    return notes

def _source_note():
    if not SRC:
        return "Data source details unavailable for this build."
    first = pd.Period(SRC["dashboard_first"], freq="M").strftime("%B %Y")
    last = pd.Period(SRC["dashboard_last"], freq="M").strftime("%B %Y")
    ver = f" (version {SRC['kaggle_version']})" if SRC.get("kaggle_version") else ""
    how = ("verified byte-for-byte against the published release"
           if SRC.get("verified_against_release") else "not verified against a release")
    origin = ("Kaggle dataset " if SRC["source"] == "Kaggle"
              else f"{SRC['source']}, mirroring Kaggle dataset ")
    return (f"Data: {origin}{SRC['dataset']}{ver}, {first} to {last}, {how}. "
            f"{SRC['dashboard_offences']:,} offences. Built {SRC['built_at']}.")

CRIME_TYPES = sorted(df["Crime Type"].unique())
LOC_TYPES = ["Urban", "Regional", "Remote"]
MONTH_OPTS = [{"label":m,"value":i+1} for i,m in enumerate(MONTHS)]

# ---- palette ---------------------------------------------------------------
# One hot accent (signal orange) for the hero and for "this one"; sun yellow,
# mint green and off-white as the other series colours; charcoal for marks
# that step back. Rising crime reads red, falling reads green.
INK="#f4f4f2"; INK2="#c9c9c6"; MUTE="#8b8b88"; SURFACE="#111111"
GRID="rgba(255,255,255,0.06)"; ACCENT="#f2471c"; GOOD="#3ddc84"; BAD="#ff5a3c"
SUN="#ffd12e"; WHITE="#f4f4f2"; BAR="#e9e9e6"; SOFT="#2c2c2b"; DARK="#0b0b0b"
SEQ_SCALE=[[0,"#5a1d0b"],[0.45,ACCENT],[1,SUN]]
HEAT_SCALE=[[0,"#171717"],[0.18,"#3a1609"],[0.55,ACCENT],[1,SUN]]
TOWN_COLOURS={"Darwin":WHITE,"Alice Springs":ACCENT,"Katherine":SUN,"Palmerston":GOOD}
TRANSITION=dict(duration=450,easing="cubic-in-out")
UNKNOWN="Unknown / not stated"
LOCATIONS=sorted(l for l in df["Location"].unique() if l!=UNKNOWN)
FONT="Manrope, Inter, system-ui, sans-serif"

# The four main towns, shown as a strip under the hero. Badge colours follow
# the series colours above so a town looks the same everywhere.
WATCH=[w for w in [("Darwin","DA",WHITE,DARK),("Alice Springs","AS",ACCENT,"#fff"),
                   ("Katherine","KA",SUN,DARK),("Tennant Creek","TC",GOOD,DARK)]
       if w[0] in LOCATIONS]
WATCH_IDS=[f"w-{i}" for i in range(len(WATCH))]

HOVER=dict(bgcolor=DARK, bordercolor="#2b2b2b", font=dict(color="#fff", size=12, family=FONT))
pio.templates["nt"]=go.layout.Template(layout=dict(
    font=dict(family=FONT, color=INK, size=13),
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", colorway=[ACCENT,SUN,GOOD,WHITE],
    # A transparent tick mark is a fixed gap between every label and its bar or line.
    xaxis=dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, tickfont=dict(color=MUTE, size=11.5),
               title_font=dict(color=MUTE, size=12), ticks="outside", ticklen=6, tickcolor="rgba(0,0,0,0)"),
    yaxis=dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, tickfont=dict(color=MUTE, size=11.5),
               title_font=dict(color=MUTE, size=12), ticks="outside", ticklen=10, tickcolor="rgba(0,0,0,0)"),
    legend=dict(font=dict(color=INK2, size=12), bgcolor="rgba(0,0,0,0)"),
    hoverlabel=HOVER,
))
T="nt"

app=dash.Dash(__name__, title="Territory Crime Atlas",
    meta_tags=[{"name":"viewport","content":"width=device-width, initial-scale=1"},
               {"name":"theme-color","content":"#060606"}],
    external_stylesheets=["https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap"])
server=app.server

# The custom PNG favicon from assets/. Styling and motion live in
# assets/style.css, assets/zz-responsive.css (named to load after style.css) and assets/motion.js, which Dash loads
# automatically.
app.index_string = '''<!DOCTYPE html>
<html lang="en">
<head>
{%metas%}
<title>{%title%}</title>
<link rel="icon" type="image/png" href="/assets/favicon.png">
{%favicon%}
{%css%}
</head>
<body>
{%app_entry%}
<footer>{%config%}{%scripts%}{%renderer%}</footer>
</body>
</html>'''

def icon(name, size=18, cls=None):
    return html.Img(src=app.get_asset_url(f"icons/{name}.svg"), alt="", className=cls,
                    style={"width":f"{size}px","height":f"{size}px","flexShrink":0})

def ibtn(name, title, **kw):
    return html.Button(icon(name), title=title, **{"aria-label": title}, className="tca-ibtn", **kw)

def card(gid, title, sub, clickable=False, extra=None, section=None, map_card=False, actions=None):
    """A chart card: heading, one-line explanation, a round marker on the
    right saying whether the chart can be clicked (after any action buttons),
    then the chart."""
    graph=dcc.Graph(id=gid, config={"displayModeBar":False})
    marker=html.Span(icon("pointer" if clickable else "bars", 17), className="tca-ibtn is-static",
                     title="Click a place to focus on it" if clickable else "")
    return html.Div(**({"id": section} if section else {}),
                    className="tca-card tca-section"+(" tca-clickable" if clickable else ""), children=[
        html.Div(className="tca-card-head", children=[
            html.Div([html.H3(title, id=f"h-{gid}", className="tca-card-title"),
                      html.P(sub, className="tca-card-sub"), *(extra or [])]),
            html.Div(className="tca-card-actions", children=[*(actions or []), marker])]),
        html.Div(graph, className="tca-map-wrap" if map_card else "tca-card-body")])

def step(ic, title, text):
    return html.Div(className="tca-step", children=[
        html.Span(icon(ic, 16), className="tca-ibtn is-static"),
        html.Div([html.B(title), html.Span(text)])])

def field(label, control):
    return html.Div(className="tca-field", children=[html.Label(label), control])

def badge(text, kind):
    return html.Span(text, className=f"tca-badge {kind}")

MARKS={y*12:{"label":str(y)} for y in YEARS if y%2==0 or y==YEARS[-1]}
# Quick presets for the period: the whole series, or one recording era.
PRESETS={"p-all":[FIRST,LAST],"p-old":[FIRST,CUT-1],"p-new":[CUT,LAST]}
# Dash 4 adds number boxes beside the slider; they would show raw month indexes,
# and the period is already spelled out above the slider.
SLIDER_OPTS=({"allow_direct_input":False}
             if "allow_direct_input" in dcc.RangeSlider().available_properties else {})
NAV=[("overview","Overview"),("places","Places"),("change","Change"),("patterns","Patterns"),
     ("fingerprint","Fingerprint"),("notes","Notes")]

header=html.Header(className="tca-top", children=[
    html.A([html.Img(src=app.get_asset_url("mark.svg"), alt=""), "Territory Crime Atlas"],
           href="#overview", className="tca-brand"),
    html.Nav(id="tca-nav", className="tca-nav", **{"aria-label":"Sections"}, children=[
        html.A(t, href=f"#{i}", className="is-active" if i=="overview" else "") for i,t in NAV]),
    html.Div(className="tca-top-actions", children=[
        html.Span(className="tca-status", children=[html.Span(className="tca-dot"),
            "Data to ", html.B(ym_label(LAST, True))]),
        html.A(icon("arrow-up-right"), href=KAGGLE_URL, target="_blank", rel="noopener",
               className="tca-ibtn", title="Open the dataset on Kaggle", **{"aria-label":"Open the dataset on Kaggle"})])])

filters=html.Div(id="filters-panel", className="tca-filters", children=html.Div(
    html.Div(className="tca-filters-inner", children=[
        html.Div(className="tca-filter-row", children=[
            field("FOCUS ON A PLACE", dcc.Dropdown(LOCATIONS, None, id="f-focus", placeholder="Whole Territory")),
            field("LOCATION TYPE", dcc.Dropdown(LOC_TYPES, [], multi=True, id="f-loc", placeholder="All locations")),
            field("CRIME TYPE", dcc.Dropdown(CRIME_TYPES, [], multi=True, id="f-crime", placeholder="All crime types")),
            field("MONTH", dcc.Dropdown(MONTH_OPTS, [], multi=True, id="f-month", placeholder="All months")),
            html.Div(className="tca-field", style={"flex":"0 0 auto","minWidth":"auto"}, children=[
                html.Label("RANK PLACES BY"),
                dcc.RadioItems(id="f-mode", value="rate", inline=True, className="tca-seg",
                    options=[{"label":"Per 1,000 residents","value":"rate"},{"label":"Raw count","value":"raw"}])])]),
        html.Div(className="tca-period", children=[
            html.Span("PERIOD", className="tca-label"),
            html.Span(id="period-label", className="tca-period-value")]),
        dcc.RangeSlider(id="f-period", min=FIRST, max=LAST, step=1, value=[FIRST,LAST],
            marks=MARKS, allowCross=False, updatemode="mouseup", **SLIDER_OPTS)])))

hero=html.Section(id="overview", className="tca-card tca-hero tca-section", children=[
    html.Div(className="tca-hero-head", children=[
        html.H2("Recorded crime overview", className="tca-hero-title"),
        html.Div(className="tca-meter", title="Share of the full series in the selected period", children=[
            html.Span(id="meter-ticks", className="tca-ticks"), html.B(id="meter-n"),
            html.Span("months in view", className="tca-meter-label")]),
        html.Div(className="tca-hero-tools", children=[
            html.Button(["Filters", html.Span(id="filters-count"), icon("chevron-down", 15, "chev")], id="filters-btn",
                        className="tca-pill-btn", **{"aria-controls":"filters-panel"}),
            ibtn("reset", "Reset every filter", id="reset"),
            ibtn("download", "Download the current selection as CSV", id="dl-btn"),
            dcc.Download(id="dl")])]),
    filters,
    html.Div(className="tca-hero-grid", children=[
        html.Div([
            html.Div("Total offences", className="tca-total-label"),
            html.Div(id="total-row", className="tca-total"),
            html.Div(id="total-sub", className="tca-total-sub"),
            html.Div(id="tiles", className="tca-tiles")]),
        html.Div(className="tca-hot", children=[
            html.Div(className="tca-hot-head", children=[
                html.Div([html.Div(id="h-g-trend", className="tca-hot-label"),
                          html.Div(id="hot-value", className="tca-hot-value")]),
                html.Div(className="tca-tabs", role="group", **{"aria-label":"Recording system"}, children=[
                    html.Button("All", id="p-all", className="tca-tab"),
                    html.Button(f"PROMIS · to {ym_label(CUT-1)}", id="p-old", className="tca-tab"),
                    html.Button(f"SerPro · {ym_label(CUT)} on", id="p-new", className="tca-tab")])]),
            dcc.Graph(id="g-trend", config={"displayModeBar":False}),
            html.Div(className="tca-hot-legend", children=[
                html.Span([html.I(style={"background":"#fff"}), "12-month average"]),
                html.Span([html.I(style={"background":"rgba(0,0,0,.18)","border":"1px solid rgba(255,255,255,.5)"}),
                           f"SerPro system · {ym_label(CUT)} on"]),
                html.Span([html.I(style={"background":SUN,"borderRadius":"50%"}),
                           f"{ym_label(CUT-1)} · provisional cutover month"])])])])])

watch=html.Div(className="tca-card tca-watch", children=[
    html.Div(["Places to watch", html.Small(id="watch-unit")], className="tca-watch-title"),
    html.Div(className="tca-watch-items", children=[
        html.Button(id=wid, className="tca-witem", n_clicks=0, title=f"Focus on {w[0]}")
        for wid,w in zip(WATCH_IDS, WATCH)]),
    html.A(icon("chevron-right"), href="#places", className="tca-ibtn", title="Every place, ranked",
           **{"aria-label":"Every place, ranked"})])

# Coordinates of every mapped place, for "Near me". The nearest place is worked
# out in the browser, so the visitor's location never leaves their device; only
# the place name comes back to the server.
PLACE_XY=[[n,round(float(r.lat),4),round(float(r.lon),4)]
          for n,r in df.groupby("Location")[["lat","lon"]].first().dropna().iterrows() if n in LOCATIONS]

insight=html.Div(id="takeaways", className="tca-card tca-insight", children=[
    html.Div(className="tca-card-head", children=[
        html.Div([html.H3([icon("sparkle", 17), "Key takeaways"], className="tca-card-title tca-title-icon"),
                  html.P("Plain-English summary. Updates with every filter, or for the place nearest you.",
                         className="tca-card-sub")]),
        html.Div(className="tca-near", children=[
            html.Button([icon("pin", 16), "Near me"], id="near-me", className="tca-pill-btn tca-near-btn",
                        title="Focus on the place nearest you. Your location is used in this browser only."),
            html.Span(id="geo-status", className="tca-geo-status", role="status")])]),
    html.Div(className="tca-insight-grid", children=[
        html.Ul(id="insight"),
        html.Div(className="tca-steps", children=[
            step("calendar","Choose a period","Drag the slider, or use the tabs above the trend."),
            step("pointer","Click any place","A bar, bubble, heatmap row or town focuses the page."),
            step("pin","Near me","Focus on the place nearest you; your location stays on your device.")])])])

PHONE_PX=720   # below this width the charts switch to their phone layouts
PLACES_H=440   # desktop height of the ranking and the map, side by side
# Where the map starts, and where its reset button returns it. Phones are
# zoomed out so the whole Territory fits the narrow width.
MAP_VIEW={"phone":{"zoom":3.85,"center":{"lat":-19.0,"lon":133.5}},
          "desk":{"zoom":4.2,"center":{"lat":-18.2,"lon":133.6}}}
PATTERNS_H=460   # desktop height of the months chart and the alcohol/DV chart
YOY_MIN=30     # fewest offences in the earlier year for a year-on-year % to be shown

def _is_phone():
    """A first guess from the browser's user agent, so a phone gets phone
    charts on the very first render. assets/motion.js then checks the real
    screen width and corrects the guess, and keeps it right on rotate/resize."""
    if not flask.has_request_context(): return False
    return "Mobi" in flask.request.headers.get("User-Agent","")

def serve_layout():
    phone=_is_phone()
    return html.Div(className="tca-frame", **{"data-phone":"1" if phone else "0"}, children=[
        dcc.Store(id="vw", data=phone), dcc.Store(id="geo"), dcc.Store(id="place-xy", data=PLACE_XY),
        dcc.Store(id="map-view", data=MAP_VIEW), PAGE])

PAGE=html.Div(className="tca-page", children=[
    header,
    html.Div(id="focus-banner", children=html.Button(id="focus-clear", style={"display":"none"})),
    hero,
    html.Div(style={"height":"18px"}),
    watch,
    html.Div(id="places", className="tca-section", children=[
        html.Div(className="tca-row tca-row-places", children=[
            card("g-rank","Where crime hits hardest","Click a bar to focus on that place.",clickable=True),
            card("g-map","Crime across the Territory",
                 "Bubble size is offences; colour is the rate per 1,000 residents a year. Grey: no reliable population.",
                 clickable=True, map_card=True,
                 actions=[ibtn("reset","Reset the map view",id="map-reset")])]),
        html.Div(className="tca-row", children=[insight])]),
    html.Div(id="change", className="tca-row tca-row-2 tca-section", children=[
        card("g-replay","Replay the years","Each place's rate, year by year, with every place kept in the same row.",
             clickable=True,
             actions=[html.Button([icon("play",15,"when-paused"),icon("pause",15,"when-playing"),
                                   html.Span("Play",className="when-paused"),html.Span("Pause",className="when-playing")],
                                  id="replay-play",className="tca-pill-btn tca-play-btn",title="Play the years")]),
        card("g-yoy","Year-on-year change by place","Green fell, red rose: the same months of the latest two years.",clickable=True)]),
    html.Div(id="patterns", className="tca-row tca-row-2 tca-section", children=[
        card("g-season","Which months are busiest","100 is an average month. Above 100 is busier than usual."),
        card("g-alcdv","Alcohol and domestic violence","Offences involving alcohol or domestic violence, for the 12 places with the most DV offences.",clickable=True)]),
    html.Div(className="tca-row", children=[card("g-mix","Each place's crime fingerprint",
        "Share of each place's offences by type. Brighter cells are a bigger share. Places are ordered by total offences; click a row to focus.",
        clickable=True, section="fingerprint")]),

    html.Div(id="notes", className="tca-card tca-notes tca-section", children=[
        html.Strong("Notes"),
        html.Ul(className="tca-notes-list", children=[html.Li(t) for t in _period_notes() + [
            "Crime types use the dataset's nine harmonised labels, which cover both recording eras; the "
            "government's detailed offence classifications differ either side of the change.",
            "Before the change, “alcohol involvement unknown” was recoded to “No”, so alcohol shares are not "
            "comparable across it.",
            "Per-1,000 rates are annualised and use 2021 census populations for every period, so they are indicative, "
            "more so the further a period is from 2021; small-population regions (e.g. Tennant Creek) have volatile rates.",
            "Koolpinyah and offences with no stated location have no map coordinates, so they are left off the map.",
            "Selecting individual months produces small samples, especially for low-population areas, so rates and "
            "trends for single months should be read with caution."]]),
        html.Div(_source_note(), id="data-source", className="tca-source")]),
    html.Footer(className="tca-foot", children=[
        html.Span("Territory Crime Atlas · recorded offences, NT Police via the NTG Open Data Portal. "
                  "Independent analysis, not endorsed by the NT Government."),
        html.Span([html.A("Dataset", href=KAGGLE_URL, target="_blank", rel="noopener"), "  ·  ",
                   html.A("Source code", href=GITHUB_URL, target="_blank", rel="noopener")])])])
app.layout=serve_layout

# ---- control callbacks ------------------------------------------------------

# The filters drawer opens and closes in the browser; no server round trip.
app.clientside_callback(
    """function(n, cls) {
        if (!n) { return window.dash_clientside.no_update; }
        var open = !(cls || '').includes('is-open');
        return ['tca-filters' + (open ? ' is-open' : ''), 'tca-pill-btn' + (open ? ' is-open' : '')];
    }""",
    Output("filters-panel","className"), Output("filters-btn","className"),
    Input("filters-btn","n_clicks"), State("filters-panel","className"), prevent_initial_call=True)

# Put the map back where it started after the visitor has zoomed or dragged it.
app.clientside_callback(
    """function(n, views, phone) {
        var gd = document.querySelector('#g-map .js-plotly-plot'), v = views && views[phone ? 'phone' : 'desk'];
        if (n && gd && v && window.Plotly) {
            Plotly.relayout(gd, {'map.center': {lat: v.center.lat, lon: v.center.lon}, 'map.zoom': v.zoom,
                                 'map.bearing': 0, 'map.pitch': 0});
        }
        return window.dash_clientside.no_update;
    }""",
    Output("map-reset","title"), Input("map-reset","n_clicks"), State("map-view","data"), State("vw","data"),
    prevent_initial_call=True)

# "Near me": the browser asks for the visitor's position and picks the nearest
# mapped place itself; only that place's name and the distance reach the server.
app.clientside_callback(
    """function(n, places) {
        var dc = window.dash_clientside, say = function (t) { dc.set_props('geo-status', {children: t}); };
        if (!n) { return dc.no_update; }
        if (!navigator.geolocation) { say("This browser can't share a location."); return dc.no_update; }
        say('Finding the nearest place…');
        navigator.geolocation.getCurrentPosition(function (pos) {
            var la = pos.coords.latitude, lo = pos.coords.longitude, best = null, rad = Math.PI / 180;
            (places || []).forEach(function (p) {
                var dLa = (p[1] - la) * rad, dLo = (p[2] - lo) * rad;
                var h = Math.pow(Math.sin(dLa / 2), 2) + Math.cos(la * rad) * Math.cos(p[1] * rad) * Math.pow(Math.sin(dLo / 2), 2);
                var km = 12742 * Math.asin(Math.sqrt(h));
                if (!best || km < best.km) { best = {place: p[0], km: Math.round(km)}; }
            });
            if (!best) { say('No mapped places to compare with.'); return; }
            say('');
            best.at = Date.now();
            dc.set_props('geo', {data: best});
        }, function (err) {
            say(err.code === 1 ? 'Location access was declined. Allow it for this site to use Near me.'
                               : 'Your location could not be found. Try again in a moment.');
        }, {enableHighAccuracy: false, timeout: 12000, maximumAge: 600000});
        return dc.no_update;
    }""",
    Output("near-me","title"), Input("near-me","n_clicks"), State("place-xy","data"), prevent_initial_call=True)

# Play/pause for the year replay, as a proper button in the card head instead
# of Plotly's own buttons crowding the bottom of the chart.
app.clientside_callback(
    """function(n) {
        var dc = window.dash_clientside, gd = document.querySelector('#g-replay .js-plotly-plot');
        var btn = 'tca-pill-btn tca-play-btn';
        if (!n || !gd || !window.Plotly || !gd._transitionData || !gd._transitionData._frames.length) { return btn; }
        if (gd.dataset.playing === '1') {
            gd.dataset.playing = '0';
            Plotly.animate(gd, [null], {mode: 'immediate', frame: {duration: 0, redraw: false}, transition: {duration: 0}});
            return btn;
        }
        var frames = gd._transitionData._frames.map(function (f) { return f.name; });
        var sl = gd._fullLayout.sliders && gd._fullLayout.sliders[0];
        var at = sl ? sl.active : 0;
        // From the last year, start again from the first.
        var seq = at >= frames.length - 1 ? frames : frames.slice(at + 1);
        gd.dataset.playing = '1';
        var done = function () { gd.dataset.playing = '0'; dc.set_props('replay-play', {className: btn}); };
        Plotly.animate(gd, seq, {mode: 'immediate', frame: {duration: 1000, redraw: false},
                                 transition: {duration: 600, easing: 'cubic-in-out'}}).then(done, done);
        return btn + ' is-playing';
    }""",
    Output("replay-play","className"), Input("replay-play","n_clicks"), prevent_initial_call=True)

@app.callback(Output("f-period","value"),
    Input("p-all","n_clicks"),Input("p-old","n_clicks"),Input("p-new","n_clicks"),Input("reset","n_clicks"),
    prevent_initial_call=True)
def preset(*_):
    return PRESETS.get(dash.ctx.triggered_id, [FIRST,LAST])

@app.callback(Output("f-loc","value"),Output("f-crime","value"),Output("f-month","value"),Output("f-mode","value"),
    Input("reset","n_clicks"),prevent_initial_call=True)
def reset(_):
    return [],[],[],"rate"

CLICK_SOURCES={"g-rank":"y","g-map":"text","g-replay":"y","g-yoy":"y","g-alcdv":"x","g-mix":"y"}

@app.callback(Output("f-focus","value"),
    *[Input(gid,"clickData") for gid in CLICK_SOURCES],*[Input(w,"n_clicks") for w in WATCH_IDS],
    Input("reset","n_clicks"),Input("focus-clear","n_clicks"),Input("geo","data"),
    State("f-focus","value"),prevent_initial_call=True)
def click_focus(*args):
    """Clicking a place in any chart or the town strip focuses the page on
    it; clicking the focused place again, or the clear button, returns to the
    whole Territory."""
    current=args[-1]; src=dash.ctx.triggered_id
    if src=="geo":
        geo=dash.ctx.triggered[0]["value"] or {}
        return geo.get("place") if geo.get("place") in LOCATIONS else current
    if src in WATCH_IDS:
        if not dash.ctx.triggered[0]["value"]: return current
        loc=WATCH[WATCH_IDS.index(src)][0]
        return None if loc==current else loc
    if src not in CLICK_SOURCES: return None
    data=dash.ctx.triggered[0]["value"]
    if not data or not data.get("points"): return current
    pt=data["points"][0]
    # Phone layouts turn some charts sideways, so look on both axes.
    loc=next((pt.get(k) for k in (CLICK_SOURCES[src],"y","x","text") if pt.get(k) in LOCATIONS), None)
    if loc is None: return current
    return None if loc==current else loc

@app.callback(Output("dl","data"),Input("dl-btn","n_clicks"),
    State("f-period","value"),State("f-loc","value"),State("f-crime","value"),
    State("f-month","value"),State("f-focus","value"),prevent_initial_call=True)
def download(_,period,locs,crimes,months,focus):
    d=fdf(period,locs,crimes,months)
    if focus: d=d[d["Location"]==focus]
    cols=["Date","Year","Month number","Data era","Location","Location Type","Crime Type",
          "Alcohol involvement","DV involvement"]
    out=d.groupby(cols,as_index=False)["Number of offences"].sum()
    name=f"nt-crime_{ym_label(period[0]).replace(' ','-')}_to_{ym_label(period[1]).replace(' ','-')}"
    return dcc.send_data_frame(out.to_csv,(name+(f"_{focus}" if focus else "")).replace(" ","-")+".csv",index=False)

def fdf(period,locs,crimes,months=None):
    lo,hi=period
    d=df[(df["ym"]>=lo)&(df["ym"]<=hi)]
    if locs: d=d[d["Location Type"].isin(locs)]
    if crimes: d=d[d["Crime Type"].isin(crimes)]
    if months: d=d[d["Month number"].isin(months)]
    return d

def tile(label, value, sub, colour):
    text=not any(c.isdigit() for c in value)   # a place name rather than a figure
    return html.Div(className="tca-tile", style={"--c":colour}, children=[
        html.Div(label, className="tca-tile-label"),
        html.Div(value, className="kpi-value"+(" is-text" if text else ""), title=value),
        html.Div(sub, className="tca-tile-sub")])

def ticks(n_sel, total=ALL_MONTHS, count=22):
    lit=max(1, round(n_sel/max(total,1)*count)) if n_sel else 0
    return [html.I(className="edge" if i==lit-1 else "on" if i<lit else "") for i in range(count)]

def spark(vals, colour, w=92, h=40):
    """A tiny trend line as an inline SVG image. Lightly smoothed so it reads
    as a shape rather than month-to-month noise."""
    v=list(vals)
    if len(v)>=3:
        v=[v[0]]+[(v[i-1]+v[i]+v[i+1])/3 for i in range(1,len(v)-1)]+[v[-1]]
    if len(v)<2: v=(v or [0])*2
    lo_,hi_=min(v),max(v); rng=(hi_-lo_) or 1; pad=7
    pts=[(pad+i*(w-2*pad)/(len(v)-1), h-pad-(x-lo_)/rng*(h-2*pad)) for i,x in enumerate(v)]
    d="M"+" L".join(f"{x:.1f} {y:.1f}" for x,y in pts)
    ex,ey=pts[-1]
    svg=(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">'
         f'<path d="{d}" fill="none" stroke="{colour}" stroke-opacity=".18" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'
         f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
         f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="6.5" fill="{colour}" fill-opacity=".25"/>'
         f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="3.2" fill="{colour}"/></svg>')
    return "data:image/svg+xml;base64,"+base64.b64encode(svg.encode()).decode()

def empty(msg, height=380):
    fig=go.Figure()
    fig.add_annotation(text=msg,showarrow=False,font=dict(color=MUTE,size=13),xref="paper",yref="paper",x=0.5,y=0.5)
    fig.update_layout(template=T,height=height,xaxis=dict(visible=False),yaxis=dict(visible=False),
        margin=dict(l=20,r=20,t=10,b=20))
    return fig

# Crime type names short enough to label a narrow heatmap column on a phone.
SHORT_CRIME={"General Theft":"Theft","Assault & Violence":"Assault","Property Damage":"Damage",
             "Residential B&E":"Home B&E","Commercial B&E":"Shop B&E","Harassment & Threats":"Threats",
             "Sexual Offences":"Sexual","Robbery & Extortion":"Robbery","Homicide":"Homicide"}

def for_touch(fig):
    """Phone charts: a finger dragging on a chart scrolls the page instead of
    zooming it (there is no reset button), and the tooltip stays readable."""
    fig.update_layout(dragmode=False, hoverlabel=dict(font=dict(size=13)))
    # Nothing on a phone chart is drawn smaller than 12px.
    fig.update_xaxes(fixedrange=True, tickfont_size=12); fig.update_yaxes(fixedrange=True, tickfont_size=12)
    for a in fig.layout.annotations or ():
        if a.font.size is None or a.font.size < 12: a.font.size = 12
    for sl in fig.layout.sliders or ():
        sl.font.size = 12
    # Only colour bars a chart already has: reading tr.marker.colorbar on a
    # plotly object would create an empty one and draw it.
    for tr in fig.data:
        js = tr.to_plotly_json()
        if "colorbar" in js: tr.colorbar.tickfont.size = 12
        elif "colorbar" in js.get("marker", {}): tr.marker.colorbar.tickfont.size = 12
    return fig

def name_margin(names, size=12.5):
    """Left margin for a column of place names, from the longest name. Plotly's
    automargin measures the labels as soon as a chart draws, which can be before
    the Manrope web font has loaded; the narrower fallback font then leaves the
    longest name cut off. Sizing from the text itself does not depend on that."""
    longest=max((len(str(n)) for n in names), default=0)
    return int(longest*size*0.56)+16

def edge_anchor(x, xs):
    """Anchor a label so it stays inside a narrow chart near either edge."""
    if not len(xs): return "center"
    lo_,hi_=xs[0],xs[-1]; f=(x-lo_)/((hi_-lo_) or 1)
    return "right" if f>0.7 else "left" if f<0.3 else "center"

def emph(names, focus, base=BAR):
    """One colour for every bar; when a place is in focus it takes the accent
    and the rest step back."""
    return [base if not focus else ACCENT if n==focus else SOFT for n in names]

def location_table(d, nmon):
    gg=d.groupby("Location").agg(off=("Number of offences","sum"),pop=("Population","first"),
        lat=("lat","first"),lon=("lon","first"))
    gg=gg[gg.index!=UNKNOWN]
    # Annualised so the rate means the same thing for one month or eighteen years.
    gg["rate"]=gg["off"]/gg["pop"]*1000*12/max(nmon,1)
    return gg

@app.callback(
    Output("period-label","children"),Output("p-all","className"),Output("p-old","className"),Output("p-new","className"),
    Output("focus-banner","children"),Output("h-g-trend","children"),Output("h-g-rank","children"),
    Output("total-row","children"),Output("total-sub","children"),Output("tiles","children"),
    Output("hot-value","children"),Output("meter-ticks","children"),Output("meter-n","children"),
    Output("watch-unit","children"),Output("filters-count","children"),
    *[Output(w,"children") for w in WATCH_IDS],*[Output(w,"className") for w in WATCH_IDS],
    Output("insight","children"),Output("g-trend","figure"),Output("g-rank","figure"),Output("g-map","figure"),
    Output("g-replay","figure"),Output("g-yoy","figure"),Output("g-alcdv","figure"),Output("g-season","figure"),Output("g-mix","figure"),
    Input("f-period","value"),Input("f-loc","value"),Input("f-crime","value"),Input("f-mode","value"),
    Input("f-month","value"),Input("f-focus","value"),Input("vw","data"),State("geo","data"))
def update(period,locs,crimes,mode,months,focus,phone=False,geo=None):
    lo,hi=period
    crosses_sel=lo<CUT<=hi
    nsel=len(window_months(lo,hi,months))
    plabel=(f"{ym_label(lo)} – {ym_label(hi)}  ·  {nsel} month{'s' if nsel!=1 else ''}"
            +(f"  ·  spans the {ym_label(CUT-1)} recording change" if crosses_sel else ""))
    tab=lambda k:"tca-tab is-active" if list(period)==PRESETS[k] else "tca-tab"
    n_active=len(locs or [])+len(crimes or [])+len(months or [])+bool(focus)+(mode!="rate")+(list(period)!=[FIRST,LAST])
    nfilt=html.Span(str(n_active), className="tca-count") if n_active else None
    d=fdf(period,locs,crimes,months)
    # `dl` is what the headline figures describe: the focused place, or everywhere.
    dl=d[d["Location"]==focus] if focus else d
    place=focus or "the Territory"
    nmon=max(nsel,1)
    total=dl["Number of offences"].sum()
    alc=dl[dl["Alcohol involvement"]=="Yes"]["Number of offences"].sum()
    dv=dl[dl["DV involvement"]=="Yes"]["Number of offences"].sum()

    banner=(html.Div(className="tca-focus", children=[
            html.Img(src=app.get_asset_url("icons/pin.svg"),alt=""),
            html.Span(["Focused on ",html.B(focus),". Headline figures, the trend and seasonality show this place; "
                       "other charts highlight it."]),
            html.Button("Show whole Territory", id="focus-clear")])
        if focus else html.Button(id="focus-clear", style={"display":"none"}))

    # Like-for-like year-on-year window (same months of consecutive years).
    cw=compare_window(lo,hi,months)
    if cw:
        Y0,Y1,cms,crosses=cw
        cmp_lbl=("" if len(cms)==12 else f"{span(cms)} ")+f"{Y0} → {Y1}"
        a=dl[(dl["Year"]==Y0)&dl["Month number"].isin(cms)]; b=dl[(dl["Year"]==Y1)&dl["Month number"].isin(cms)]
        s0,s1=a["Number of offences"].sum(),b["Number of offences"].sum()
    else:
        Y0=Y1=None; crosses=False; s0=s1=0
    if cw and s0:
        yoy=(s1-s0)/s0*100
        ytxt=f"↘ {abs(yoy):.0f}%" if yoy<0 else f"↗ {yoy:.0f}%"
        ykind="flat" if crosses else ("good" if yoy<0 else "bad")
        ysub=cmp_lbl+(" · indicative, spans the change" if crosses else "")
    elif cw: ytxt,ykind,ysub="—","flat",f"no offences in {Y0} to compare with"
    else: ytxt,ykind,ysub="—","flat","year-on-year needs the same months of the year before"

    gg=location_table(d,nmon)
    gg_rate=gg.dropna(subset=["pop"])  # only locations with verified population
    src,val=(gg_rate,"rate") if mode=="rate" else (gg,"off")
    ranked=src.sort_values(val,ascending=False)
    top_region=ranked.index[0] if len(ranked) else "—"

    # ---- plain-English takeaways ----
    ins=[]
    if focus and geo and geo.get("place")==focus:
        km=geo.get("km",0)
        ins.append(html.Li(className="is-near", children=(
            ["You are in or close to ",html.B(focus),", so the figures below describe it."]
            if km<15 else
            [html.B(focus)," is the nearest place in this data to you, about ",html.B(f"{km:,} km")," away."]
            if km<=250 else
            ["You appear to be outside the Northern Territory. The nearest place in this data is ",html.B(focus),
             f", about {km:,} km away, so these figures describe it rather than where you are."])))
    if cw and s0:
        ins.append(html.Li([f"Recorded offences in {place} ",html.B(f"{'fell' if yoy<0 else 'rose'} {abs(yoy):.0f}%"),
            f" from {Y0} to {Y1}"+(f" ({span(cms)})" if len(cms)<12 else "")
            +(", but that comparison spans the change in police recording systems, so treat it as indicative." if crosses else ".")]))
    if focus and focus not in gg.index:
        ins.append(html.Li([html.B(focus)," has no offences in this selection. The location type or crime type "
            "filters may exclude it; press Reset to clear them."]))
    elif focus:
        if focus in ranked.index:
            pos=list(ranked.index).index(focus)+1
            ins.append(html.Li([html.B(focus),f" ranks {pos} of {len(ranked)} places "
                +("per resident" if mode=="rate" else "by number of offences")
                +(f", at {gg.loc[focus,'rate']:,.0f} offences per 1,000 residents a year." if pd.notna(gg.loc[focus,'pop']) else ".")]))
        else:
            ins.append(html.Li([html.B(focus)," has no reliable population figure, so it is ranked by count only."]))
        mix=dl.groupby("Crime Type")["Number of offences"].sum().sort_values(ascending=False)
        if len(mix) and total:
            ins.append(html.Li(["Its most common offence is ",html.B(mix.index[0].lower()),
                f", {mix.iloc[0]/total*100:.0f}% of the total. Alcohol was involved in {alc/total*100:.0f}% of offences "
                f"(Territory-wide {d[d['Alcohol involvement']=='Yes']['Number of offences'].sum()/max(d['Number of offences'].sum(),1)*100:.0f}%)."]))
    elif len(gg) and len(gg_rate):
        hi_vol=gg['off'].idxmax()
        hi_rate=gg_rate['rate'].idxmax()
        ratio=gg_rate['rate'].max()/gg_rate['rate'].min() if gg_rate['rate'].min()>0 else 0
        ins.append(html.Li(["By volume the largest count is in ",html.B(hi_vol),", but per resident ",html.B(hi_rate),
            f" is the most affected, about {ratio:.0f}× the rate of the least affected. "
            "Resourcing by raw counts alone would under-serve smaller remote communities."]))
    if crosses_sel:
        ins.append(html.Li(["This period includes both sides of the ",html.B(f"{ym_label(CUT-1,True)} change"),
            " from PROMIS to SerPro; use the tabs above the trend to look at one recording system at a time."]))
    insight=ins or [html.Li("No offences match this selection.")]

    # ---- headline figures ----
    wm=window_months(lo,hi,months)
    ser=dl.groupby("ym")["Number of offences"].sum().reindex(wm,fill_value=0)
    total_row=[html.Div(f"{total:,.0f}", className="kpi-value"), badge(ytxt, ykind)]
    total_sub=f"{place if focus else 'Territory'} · {ym_label(lo)} – {ym_label(hi)}  ·  {ysub}"
    if focus:
        pos_txt=(f"#{list(ranked.index).index(focus)+1} of {len(ranked)}" if focus in ranked.index else "—")
        t1=tile(f"{focus} rank", pos_txt, "per 1,000 residents a year" if mode=="rate" else "by total offences", ACCENT)
    else:
        t1=tile("Highest "+("rate" if mode=="rate" else "volume"), top_region,
                "per 1,000 residents a year" if mode=="rate" else "total offences", ACCENT)
    if len(ser) and ser.max()>0:
        pk=int(ser.idxmax()); t2=tile("Busiest month", f"{ser[pk]:,.0f}", ym_label(pk, True), SUN)
    else:
        t2=tile("Busiest month", "—", "no offences in this selection", SUN)
    tiles=[t1, t2,
           tile("Alcohol involved", f"{alc/total*100:.0f}%" if total else "—", f"{alc:,.0f} offences", GOOD),
           tile("Domestic violence", f"{dv/total*100:.0f}%" if total else "—", f"{dv:,.0f} offences", WHITE)]
    avg=total/nmon
    if len(ser):
        last_m=wm[-1]; last_v=ser.iloc[-1]
        arrow="↗" if last_v>avg else "↘"
        hot_value=[html.Div(f"{avg:,.0f}", className="kpi-value"),
                   badge(f"{arrow} {ym_label(last_m)} · {last_v:,.0f}", "light")]
    else:
        hot_value=[html.Div("—", className="kpi-value")]
    trend_title=f"Average offences a month in {focus}" if focus else "Average offences a month"

    # ---- places to watch ----
    watch_unit="per 1,000 residents a year" if mode=="rate" else "total offences in the period"
    w_children, w_classes=[], []
    for name,abbr,bg,fg in WATCH:
        sub=d[d["Location"]==name]
        if mode=="rate" and name in gg_rate.index:
            vtxt=f"{gg_rate.loc[name,'rate']:,.0f}"
        else:
            vtxt=f"{sub['Number of offences'].sum():,.0f}"
        ctxt, ccls, col = "—", "flat", MUTE
        if cw:
            a0=sub[(sub["Year"]==Y0)&sub["Month number"].isin(cms)]["Number of offences"].sum()
            a1=sub[(sub["Year"]==Y1)&sub["Month number"].isin(cms)]["Number of offences"].sum()
            if a0:
                ch=(a1-a0)/a0*100
                ctxt=f"{ch:+.1f}%"
                ccls="flat" if crosses else ("down" if ch<0 else "up")
                col=MUTE if crosses else (GOOD if ch<0 else BAD)
        sp=sub.groupby("ym")["Number of offences"].sum().reindex(wm,fill_value=0).tail(24)
        w_children.append([
            html.Span(abbr, className="tca-wbadge", style={"background":bg,"color":fg}),
            html.Span(className="tca-wtext", children=[
                html.Div(name, className="tca-wname"),
                html.Div(className="tca-wvals", children=[html.B(vtxt), html.Span(ctxt, className=ccls)]),
                html.Div(cmp_lbl if cw else " ", className="tca-wunit")]),
            html.Img(src=spark(sp.values, col), className="tca-spark", alt="")])
        w_classes.append("tca-witem"+(" is-focus" if focus==name else ""))

    # (0) monthly trend, on the orange card. The 12-month average is computed
    # separately on each side of the recording-system change so it never
    # blends PROMIS and SerPro months.
    xs=[pd.Timestamp(year=m//12,month=m%12+1,day=1) for m in ser.index]
    fig_trend=go.Figure()
    line_kw=(dict(mode="lines",line=dict(width=1.1,color="rgba(255,255,255,0.72)"),fill="tozeroy",
                  fillpattern=dict(shape="/",fgcolor="rgba(255,255,255,0.24)",bgcolor="rgba(255,255,255,0.05)",
                                   size=7,solidity=0.14))
             if not months else dict(mode="markers",marker=dict(size=7,color="#fff")))
    fig_trend.add_scatter(x=xs,y=ser.values,name="Monthly offences",**line_kw,
        hovertemplate="<b>%{y:,.0f}</b> offences<extra></extra>")
    if not months:
        for part in (ser[ser.index<CUT],ser[ser.index>=CUT]):
            if len(part)>=12:
                roll=part.rolling(12).mean()
                fig_trend.add_scatter(x=[xs[wm.index(m)] for m in part.index],y=roll.values,mode="lines",
                    name="12-month average",showlegend=False,line=dict(width=2.8,color="#fff",shape="spline",smoothing=0.6),
                    hovertemplate="<b>%{y:,.0f}</b> 12-month average<extra></extra>")
    if CUT-1 in ser.index:
        fig_trend.add_scatter(x=[xs[wm.index(CUT-1)]],y=[ser[CUT-1]],mode="markers",name="Provisional cutover month",
            marker=dict(size=12,color=SUN,line=dict(width=3,color="#fff")),showlegend=False,
            hovertemplate="<b>%{y:,.0f}</b> provisional cutover month<extra></extra>")
    if crosses_sel:
        brk=pd.Timestamp(year=CUT//12,month=CUT%12+1,day=1)-pd.Timedelta(days=15)
        fig_trend.add_shape(type="rect",xref="x",yref="paper",x0=brk,x1=xs[-1]+pd.Timedelta(days=15),y0=0,y1=1,
            fillcolor="rgba(0,0,0,0.13)",line_width=0,layer="below")
        fig_trend.add_shape(type="line",xref="x",yref="paper",x0=brk,x1=brk,y0=0,y1=1,
            line=dict(color="rgba(255,255,255,0.75)",width=1.2,dash="dot"))
        fig_trend.add_annotation(x=brk,y=0.03,xref="x",yref="paper",xanchor="center",yanchor="bottom",showarrow=False,
            text="PROMIS | SerPro" if phone else "PROMIS  ←  →  SerPro",bgcolor=DARK,borderpad=5 if phone else 6,
            font=dict(size=10.5 if phone else 11,color="#fff"))
    # Label the peak so the story reads without hovering, styled like a tooltip.
    if len(ser) and ser.max()>0:
        pk=ser.idxmax()
        fig_trend.add_annotation(x=xs[wm.index(pk)],y=ser[pk],text=f"<b>{ser[pk]:,.0f}</b>  peak · {ym_label(pk)}",
            showarrow=True,arrowhead=0,arrowcolor="rgba(255,255,255,0.8)",ax=0,ay=-30,bgcolor=DARK,
            xanchor=edge_anchor(wm.index(pk),range(len(wm))) if phone else "center",
            borderpad=5 if phone else 6,font=dict(size=11 if phone else 11.5,color="#fff"))
    fig_trend.update_layout(template=T,height=250 if phone else 300,
        margin=dict(l=36,r=6,t=40,b=26) if phone else dict(l=44,r=10,t=36,b=30),showlegend=False,
        font=dict(color="#fff"),hovermode="x unified",hoverlabel=HOVER,
        xaxis=dict(showgrid=True,gridcolor="rgba(255,255,255,0.16)",linecolor="rgba(0,0,0,0)",zeroline=False,
                   tickfont=dict(color="rgba(255,255,255,0.85)",size=11.5 if phone else 12),nticks=5 if phone else None,
                   showspikes=True,spikemode="across",
                   spikethickness=1,spikecolor="rgba(255,255,255,0.8)",spikedash="solid",hoverformat="%B %Y"),
        yaxis=dict(showgrid=False,zeroline=False,tickformat="~s",tickfont=dict(color="rgba(255,255,255,0.85)",size=12),
                   rangemode="tozero",nticks=5 if phone else None))

    # (1) ranking — the leader in the accent, the rest in off-white.
    gr=src.sort_values(val).tail(12)
    if focus and focus in src.index and focus not in gr.index:
        gr=pd.concat([src.loc[[focus]],gr.iloc[1:]])     # keep the focused place on screen
    rank_title=(["Where crime hits hardest", html.Span(" · per 1,000 a year", className="tca-card-unit")] if mode=="rate"
                else ["Where crime is highest", html.Span(" · total offences", className="tca-card-unit")])
    if len(gr):
        x=gr[val]
        cols=(emph(gr.index,focus) if focus else [ACCENT if n==gr.index[-1] else BAR for n in gr.index])
        fig_rank=go.Figure(go.Bar(x=x,y=gr.index,orientation="h",marker=dict(color=cols,cornerradius=6),
            text=[f"{v:,.0f}" for v in x],textposition="outside",cliponaxis=False,
            textfont=dict(size=12,color=INK),
            hovertemplate="<b>%{x:,.0f}</b> "+("per 1,000 a year" if mode=="rate" else "offences")+"<br>%{y}<extra></extra>"))
        # Phones: the margin is sized to the place names (automargin) rather than
        # a fixed desktop width, so the bars get the rest of the screen.
        fig_rank.update_layout(template=T,height=34*len(gr)+40 if phone else PLACES_H,
            margin=dict(l=name_margin(gr.index,12),r=44,t=6,b=28) if phone else dict(l=name_margin(gr.index),r=52,t=6,b=30),bargap=0.38,
            xaxis=dict(title=None,range=[0,x.max()*(1.25 if phone else 1.2)],showgrid=True,nticks=4 if phone else None),
            yaxis=dict(title=None,automargin=True,tickfont=dict(color=INK2,size=12.5)),
            transition=TRANSITION)
    else:
        fig_rank=empty("No offences match this selection")

    # (2) MAP — Carto dark tiles. Bubble = volume; colour = per-1,000 rate where
    # a verified population exists, grey where it doesn't (honest about coverage).
    md=gg.dropna(subset=["lat","lon"]).copy()
    md_rate=md.dropna(subset=["pop"])
    md_norate=md[md["pop"].isna()]
    fig_map=go.Figure()
    size=lambda s:s/max(gg["off"].max(),1)*38+8
    if focus and focus in md.index:
        r=md.loc[focus]
        fig_map.add_scattermap(lat=[r["lat"]],lon=[r["lon"]],text=[focus],mode="markers",hoverinfo="skip",
            marker=dict(size=size(r["off"])+18,color="rgba(255,255,255,0.22)"))
    if len(md_norate):
        fig_map.add_scattermap(lat=md_norate["lat"],lon=md_norate["lon"],
            text=md_norate.index,mode="markers",
            marker=dict(size=size(md_norate["off"]),color="#5a5a58",opacity=0.9),
            name="count only (no rate)",
            hovertemplate="<b>%{customdata:,.0f}</b> offences<br>%{text} · rate n/a<extra></extra>",
            customdata=md_norate["off"])
    if len(md_rate):
        fig_map.add_scattermap(uid="map-rate-phone" if phone else "map-rate-desk",   # see the heatmap's uid
            lat=md_rate["lat"],lon=md_rate["lon"],
            text=md_rate.index,mode="markers",
            marker=dict(size=size(md_rate["off"]),color=md_rate["rate"],colorscale=SEQ_SCALE,opacity=0.95,
                showscale=True,cmin=0,cmax=md_rate["rate"].max(),
                # Phones: a horizontal colour bar along the bottom, so it does
                # not cover the eastern half of a narrow map.
                colorbar=(dict(orientation="h",title=dict(text="per 1,000 a year",side="top",font=dict(color=INK2,size=12)),
                              tickfont=dict(color=INK2,size=11),thickness=8,len=0.62,outlinewidth=0,
                              x=0.5,xanchor="center",y=-0.02,yanchor="top",xpad=10,ypad=6)
                          if phone else
                          dict(title=dict(text="per 1,000<br>a year",font=dict(color=MUTE,size=11)),
                              tickfont=dict(color=MUTE,size=10.5),thickness=10,len=0.62,outlinewidth=0,
                              bgcolor="rgba(11,11,11,0.6)",x=0.985,xanchor="right"))),
            name="rate available",
            hovertemplate="<b>%{customdata[1]:,.0f}</b> per 1,000 a year<br>%{text} · %{customdata[0]:,.0f} offences<extra></extra>",
            customdata=md_rate[["off","rate"]].values)
    # Phones: zoomed out so the whole Territory fits the narrow width.
    fig_map.update_layout(map_style="carto-darkmatter",map_zoom=MAP_VIEW["phone" if phone else "desk"]["zoom"],
        map_center=MAP_VIEW["phone" if phone else "desk"]["center"],paper_bgcolor=SURFACE,hoverlabel=HOVER,
        height=470 if phone else PLACES_H-8,margin=dict(l=0,r=0,t=0,b=70) if phone else dict(l=0,r=0,t=0,b=0),showlegend=False)

    # (3) replay — one frame per year in the period. The order of places is
    # fixed by their overall rank so each bar can be followed as it grows.
    fig_replay=None   # drawn after the year-on-year chart, at the same height

    # (4) YoY — same like-for-like window as the headline figure
    piv=pd.DataFrame()
    change_h=520   # desktop height of both charts in the Change row
    if cw:
        w=d[d["Month number"].isin(cms)&d["Year"].isin([Y0,Y1])]
        piv=w.groupby(["Location","Year"])["Number of offences"].sum().unstack()
    small=[]
    if cw and {Y0,Y1}.issubset(piv.columns):
        piv=piv.dropna(subset=[Y0,Y1]); piv=piv[piv.index!=UNKNOWN]
        # A handful of offences turns into a huge percentage (3 → 5 is +67%),
        # so places below this many in the earlier year are left out.
        small=piv[piv[Y0]<YOY_MIN].index.tolist(); piv=piv[piv[Y0]>=YOY_MIN]
        change_h=max(520,20*len(piv)+96)
        piv["y"]=(piv[Y1]-piv[Y0])/piv[Y0]*100; piv=piv.sort_values("y")
        rng=max(abs(piv["y"].min()),abs(piv["y"].max()),1)*(1.45 if phone else 1.25)
        cols=["#6b6b68" if crosses else GOOD if v<0 else BAD for v in piv["y"]]
        if focus: cols=[c if n==focus else SOFT for c,n in zip(cols,piv.index)]
        fig_yoy=go.Figure(go.Bar(x=piv["y"],y=piv.index,orientation="h",marker=dict(color=cols,cornerradius=5),
            text=[f"{v:+.0f}%" for v in piv["y"]],textposition="outside",cliponaxis=False,
            textfont=dict(size=12,color=INK),
            customdata=piv[[Y0,Y1]].values,
            hovertemplate="<b>%{x:+.0f}%</b><br>%{y}: %{customdata[0]:,.0f} → %{customdata[1]:,.0f}<extra></extra>"))
        fig_yoy.update_xaxes(range=[-rng,rng],zeroline=True,zerolinecolor="rgba(255,255,255,0.22)",zerolinewidth=1)
        # One caption under the chart: what the axis measures, whether it spans
        # the recording change, and which places were too small to show.
        cap=[f"% change, {cmp_lbl}"+(" · indicative, spans the change" if crosses and not phone else "")]
        if crosses and phone: cap.append("indicative, spans the change")
        if small: cap.append(f"Left out, under {YOY_MIN} offences: "+", ".join(small))
        # Phones: right-aligned under the chart, so it can run into the label column.
        fig_yoy.add_annotation(xref="paper",yref="paper",x=1 if phone else 0.5,y=0,yshift=-30,
            xanchor="right" if phone else "center",yanchor="top",showarrow=False,align="right" if phone else "center",
            font=dict(size=12,color=MUTE),text="<br>".join(cap))
        fig_yoy.update_layout(template=T,height=24*len(piv)+62+18*len(cap) if phone else change_h,
            margin=dict(l=name_margin(piv.index,12),r=10,t=6,b=38+18*len(cap)) if phone
                   else dict(l=name_margin(piv.index,12),r=50,t=6,b=38+18*len(cap)),bargap=0.3,
            xaxis=dict(nticks=3 if phone else None,tickangle=0,ticksuffix="%" if phone else "",title=None),
            yaxis=dict(title=None,automargin=True,tickfont=dict(color=INK2,size=12)),transition=TRANSITION)
    else:
        fig_yoy=empty("Needs the same months of the year before in the period")

    fig_replay=replay(d,lo,hi,months,mode,focus,phone,height=None if phone else change_h)

    # (5) alcohol & DV
    inv=d.groupby("Location").apply(lambda x:pd.Series({
        "Alcohol":x[x["Alcohol involvement"]=="Yes"]["Number of offences"].sum(),
        "DV":x[x["DV involvement"]=="Yes"]["Number of offences"].sum()}),
        include_groups=False)
    fig_alc=go.Figure()
    if len(inv):
        inv=inv[inv.index!=UNKNOWN].sort_values("DV",ascending=False).head(12).reset_index()
        op=[1 if not focus or n==focus else 0.25 for n in inv["Location"]]
        # Bars run sideways so every place name reads level, instead of
        # slanted names squeezed under narrow columns.
        for col_,name_,colour in (("Alcohol","Alcohol involved",ACCENT),("DV","Domestic violence",WHITE)):
            fig_alc.add_bar(y=inv["Location"],x=inv[col_],orientation="h",name=name_,
                marker=dict(color=colour,opacity=op,cornerradius=4),
                hovertemplate="<b>%{x:,.0f}</b> "+name_.lower()+"<extra></extra>")
    fig_alc.update_layout(template=T,barmode="group",bargap=0.28,bargroupgap=0.08,
        height=40*max(len(inv),1)+90 if phone else PATTERNS_H,
        margin=dict(l=name_margin(inv["Location"],12) if len(inv) else 6,r=14 if phone else 24,t=44,b=40),
        hovermode="y unified",
        xaxis=dict(title="Offences",tickformat="~s",nticks=5,side="bottom"),
        yaxis=dict(autorange="reversed",automargin=True,showgrid=False,tickfont=dict(color=INK2,size=12)),
        legend=dict(orientation="h",xref="container",yref="container",x=0.02 if phone else 0.01,y=1,yanchor="top",
                    xanchor="left",font=dict(size=12.5)),transition=TRANSITION)

    # (6) seasonality — indexed to each line's own mean (pattern, not volume).
    # Each calendar month is averaged over the years it appears in, so a
    # partial year does not inflate the months it covers.
    def season(frame):
        s=frame.groupby(["Year","Month number"])["Number of offences"].sum().groupby("Month number").mean()
        return s/s.mean()*100 if len(s) and s.mean() else s
    lines=([(focus,dl,ACCENT),("Whole Territory",d,MUTE)] if focus else
           [(r,d[d["Location"]==r],TOWN_COLOURS[r]) for r in TOWN_COLOURS])
    fig_sea=go.Figure()
    ends=[]
    for name,frame,col in lines:
        idx=season(frame)
        if not len(idx): continue
        xm=[MONTHS[int(m)-1] for m in idx.index]
        fig_sea.add_scatter(x=xm,y=idx.values,mode="lines+markers",name=name,
            line=dict(width=2.2,color=col,dash="dot" if name=="Whole Territory" else "solid",shape="spline",smoothing=0.4),
            marker=dict(size=7,color=col,line=dict(width=2,color=SURFACE)),
            hovertemplate="<b>%{y:.0f}</b> "+name+"<extra></extra>")
        ends.append([float(idx.values[-1]),name,xm[-1],col])
    # Direct labels at the line ends, nudged apart so close lines stay legible.
    ends.sort()
    for i in range(1,len(ends)):
        ends[i][0]=max(ends[i][0],ends[i-1][0]+3.4)
    # Desktop: names at the line ends. Phones: a legend above, so the lines
    # get the full width instead of giving a third of it to labels.
    if not phone:
        for y,name,xl,col in ends:
            fig_sea.add_annotation(x=xl,y=y,text=name,xanchor="left",showarrow=False,xshift=10,font=dict(size=11.5,color=col))
    fig_sea.add_hline(y=100,line_color="rgba(255,255,255,0.18)",line_dash="dot")
    if phone:
        fig_sea.update_layout(template=T,height=330,margin=dict(l=40,r=8,t=58,b=30),showlegend=True,
            legend=dict(orientation="h",xref="container",yref="container",x=0.02,y=1,yanchor="top",xanchor="left",
                        font=dict(size=12.5),itemwidth=30),
            hovermode="x unified",
            # One letter per month keeps all twelve upright and legible; the
            # tooltip gives the full name.
            xaxis=dict(showgrid=False,tickmode="array",tickvals=MONTHS,ticktext=[m[0] for m in MONTHS],
                       tickfont=dict(size=12,color=INK2)),
            yaxis=dict(nticks=6))
    else:
        fig_sea.update_layout(template=T,height=PATTERNS_H,margin=dict(l=64,r=108,t=10,b=40),showlegend=False,
            yaxis_title="index (100 = average month)",hovermode="x unified",xaxis=dict(showgrid=False))

    # (7) crime fingerprint — share of each place's offences, as a heatmap:
    # one warm ramp reads more easily than nine stacked colours.
    comp=d.groupby(["Location","Crime Type"])["Number of offences"].sum().unstack(fill_value=0)
    comp=comp[comp.index!=UNKNOWN]
    if len(comp):
        comp=comp.loc[comp.sum(axis=1).sort_values(ascending=False).index]
        comp=comp[comp.sum().sort_values(ascending=False).index]
        pct=comp.div(comp.sum(axis=1),axis=0)*100
        # Phones: short crime names standing upright above the columns, the
        # colour key below, and the full names in the tooltip.
        # Desktop: full names, upright on two lines above the columns.
        xlab=([SHORT_CRIME.get(c,c) for c in pct.columns] if phone else
              [c.replace(" & ","&nbsp;&<br>").replace(" ","<br>",1) if " " in c else c for c in pct.columns])
        bar_=(dict(orientation="h",title=dict(text="% of each place's offences",side="top",font=dict(color=INK2,size=12)),
                   tickfont=dict(color=INK2,size=11),thickness=8,len=0.9,ticksuffix="%",outlinewidth=0,
                   x=0.5,xanchor="center",y=-0.01,yanchor="top",ypad=4)
              if phone else
              dict(title=dict(text="% of<br>offences",font=dict(color=MUTE,size=11)),tickfont=dict(color=MUTE,size=10.5),
                   thickness=10,ticksuffix="%",outlinewidth=0))
        # One uid per layout. Plotly redraws a colour bar in place when only its
        # settings change, and when it turns from horizontal (phone) to vertical
        # (desktop) it leaves the old labels behind, squashing the chart after a
        # phone is rotated. A new uid makes Plotly draw the colour bar afresh.
        fig_mix=go.Figure(go.Heatmap(uid="mix-heat-phone" if phone else "mix-heat-desk",
            z=pct.values,x=xlab,y=pct.index,colorscale=HEAT_SCALE,
            xgap=2 if phone else 3,ygap=2 if phone else 3,customdata=np.dstack([comp.values,np.tile(pct.columns,(len(pct),1))]),
            colorbar=bar_,
            # Desktop cells are wide enough to carry their own percentage.
            **({} if phone else dict(texttemplate="%{z:.0f}%",textfont=dict(size=11.5,family=FONT))),
            hovertemplate="<b>%{z:.0f}%</b> of offences<br>%{y} · %{customdata[1]}<br>%{customdata[0]:,.0f} offences<extra></extra>"))
        if phone:
            fig_mix.update_layout(template=T,height=26*len(pct)+170,margin=dict(l=name_margin(pct.index,12),r=6,t=6,b=70),
                plot_bgcolor=SURFACE,
                yaxis=dict(autorange="reversed",automargin=True,showgrid=False,tickfont=dict(color=INK2,size=12)),
                xaxis=dict(side="top",tickangle=-90,automargin=True,showgrid=False,tickfont=dict(color=INK2,size=12)))
        else:
            fig_mix.update_layout(template=T,height=26*len(pct)+70,margin=dict(l=name_margin(pct.index,12),r=10,t=6,b=10),
                plot_bgcolor=SURFACE,
                yaxis=dict(autorange="reversed",automargin=True,showgrid=False,tickfont=dict(color=INK2,size=12)),
                xaxis=dict(side="top",tickangle=0,automargin=True,showgrid=False,tickfont=dict(color=INK2,size=12)))
        if focus in pct.index:
            i=list(pct.index).index(focus)
            fig_mix.add_shape(type="rect",xref="paper",x0=0,x1=1,yref="y",y0=i-0.5,y1=i+0.5,
                line=dict(color=WHITE,width=2))
    else:
        fig_mix=empty("No offences match this selection")

    if phone:
        for f in (fig_trend,fig_rank,fig_map,fig_replay,fig_yoy,fig_alc,fig_sea,fig_mix): for_touch(f)
    return (plabel,tab("p-all"),tab("p-old"),tab("p-new"),banner,trend_title,rank_title,
            total_row,total_sub,tiles,hot_value,ticks(nsel),str(nsel),watch_unit,nfilt,
            *w_children,*w_classes,
            insight,fig_trend,fig_rank,fig_map,fig_replay,fig_yoy,fig_alc,fig_sea,fig_mix)

def replay(d,lo,hi,months,mode,focus,phone=False,height=None):
    years=sorted(set(m//12 for m in window_months(lo,hi,months)))
    by=d.groupby(["Year","Location"]).agg(off=("Number of offences","sum"),pop=("Population","first")).reset_index()
    by=by[by["Location"]!=UNKNOWN]
    if mode=="rate": by=by.dropna(subset=["pop"])
    if by.empty or not years: return empty("No offences match this selection")
    nm={y:len([m for m in window_months(lo,hi,months) if m//12==y]) for y in years}
    by["val"]=(by["off"]/by["pop"]*1000*12/by["Year"].map(nm)) if mode=="rate" else by["off"]
    order=by.groupby("Location")["val"].mean().sort_values().tail(10).index.tolist()
    if focus and focus in by["Location"].values and focus not in order: order=[focus]+order[1:]
    piv=by.pivot(index="Year",columns="Location",values="val").reindex(index=years,columns=order).fillna(0)
    xmax=piv.values.max()*1.18 or 1
    unit="per 1,000 a year" if mode=="rate" else "offences"
    def era(y):
        if y*12+11<CUT: return "recorded under PROMIS"
        if y*12>=CUT: return "recorded under SerPro"
        return "PROMIS to November, SerPro from December"
    def bar(y):
        v=piv.loc[y]
        return go.Bar(x=v.values,y=order,orientation="h",marker=dict(color=emph(order,focus),cornerradius=6),
            text=[f"{x:,.0f}" for x in v.values],textposition="outside",cliponaxis=False,textfont=dict(color=INK,size=12),
            hovertemplate="<b>%{x:,.0f}</b> "+unit+"<br>%{y} · "+str(y)+"<extra></extra>")
    def label(y):
        # The year is drawn as a text layer in the frame itself: layout
        # annotations do not follow animation frames.
        part=f" ({span([m%12+1 for m in window_months(lo,hi,months) if m//12==y])})" if nm[y]<12 else ""
        base=dict(mode="text",x=[xmax*0.99],textposition="middle left",hoverinfo="skip",showlegend=False)
        return [go.Scatter(**base,y=[order[min(1,len(order)-1)]],text=[f"<b>{y}</b>"],
                           textfont=dict(size=36 if phone else 46,color="rgba(255,255,255,0.13)")),
                go.Scatter(**base,y=[order[0]],text=[era(y)+part],textfont=dict(size=12 if phone else 11.5,color=MUTE))]
    fig=go.Figure(data=[bar(years[0]),*label(years[0])],
        frames=[go.Frame(data=[bar(y),*label(y)],name=str(y)) for y in years])
    # Play/Pause is a button in the card head (see the clientside callback), so
    # only the year slider sits under the chart. Plotly places it as a fraction
    # of the plot height; it is worked out from pixels so the gap under the
    # axis labels stays the same at every height.
    H=height or (470 if phone else 520); T_,B_=6,(96 if phone else 84)
    below=lambda px: -px/(H-T_-B_)
    fig.update_layout(template=T,height=H,
        margin=dict(l=name_margin(order,12),r=40,t=T_,b=B_) if phone else dict(l=name_margin(order,12),r=50,t=T_,b=B_),
        xaxis=dict(range=[0,xmax],title=None,nticks=4 if phone else None),
        yaxis=dict(categoryorder="array",categoryarray=order,automargin=True,tickfont=dict(color=INK2,size=12)),
        bargap=0.3,showlegend=False)
    if len(years)>1:
        fig.update_layout(
            sliders=[dict(active=0,x=0,y=below(34),len=1,xanchor="left",yanchor="top",
                pad=dict(t=0,b=0,l=0,r=0),currentvalue=dict(visible=False),
                font=dict(size=12 if phone else 11.5,color=MUTE,family=FONT),bgcolor="#2a2a2a",bordercolor="#2a2a2a",borderwidth=0,
                tickcolor="#2a2a2a",activebgcolor=ACCENT,
                # Every year is labelled and Plotly draws every second (or
                # third...) one so they never touch. Phones use '08-style
                # years, short enough that every other year, the last one
                # included, fits.
                steps=[dict(label=f"’{y%100:02d}" if phone else str(y),method="animate",
                            args=[[str(y)],dict(mode="immediate",frame=dict(duration=0,redraw=False),
                                                transition=dict(duration=300))]) for y in years])])
    return fig

if __name__=="__main__":
    app.run(debug=True)
