"""NBA slate page (same look and site navigation as NFL/NHL)."""

import json

import pandas as pd
import os
import sys

sys.path.insert(1, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import report  # noqa: E402

Q = ["mean", "p10", "p25", "median", "p75", "p90"]


def player_payload(tab, meta, dists):
    m = meta.set_index(["game_id", "team", "player_id"])
    out = []
    for (gid, team, pid), x in tab.groupby(["game_id", "team", "player_id"], sort=False):
        r = x.iloc[0]
        k = f"{gid}|{team}|{r['name']}"
        mm = m.loc[(gid, team, pid)] if (gid, team, pid) in m.index else None
        s = {mode: {row.stat: [round(float(getattr(row, q)), 2) for q in Q] for row in y.itertuples()}
             for mode, y in x.groupby("model")}
        out.append(dict(k=k, g=int(gid), t=team, o=r["opp"], n=r["name"], id=int(pid), pos=r["pos"],
                        pg=None if mm is None else mm.pg, st=None if mm is None else mm.status,
                        note=None if mm is None else (mm.note or ""), start=None if mm is None else bool(mm.starter == 1),
                        trend=None if mm is None or pd.isna(mm.min_trend) else round(float(mm.min_trend), 1),
                        lu=None if mm is None or "lineup" not in mm.index or not isinstance(mm.lineup, str) else mm.lineup,
                        ls=None if mm is None or "last_start" not in mm.index or pd.isna(mm.last_start) else int(mm.last_start),
                        gp=None if mm is None else int(mm.games_prior or 0), s=s,
                        ar=None if mm is None or "arch_name" not in mm.index else mm.arch_name,
                        va=None if mm is None or "dva_pts" not in mm.index else {c: round(float(mm["dva_" + c]), 3) for c in ("pts", "fg3m", "stl") if "dva_" + c in mm.index and pd.notna(mm["dva_" + c])},
                        x=None if mm is None or "x_gp" not in mm.index or pd.isna(mm.x_gp) else {
                            k_: (None if pd.isna(mm[c]) else round(float(mm[c]), 3 if c in ("x_rr", "x_ar") else 1))
                            for k_, c in (("gp", "x_gp"), ("season", "x_season"), ("fg3a", "x_fg3a"), ("fg3a10", "x_fg3a10"), ("rch", "x_rch"), ("rr", "x_rr"),
                                          ("ach", "x_ach"), ("ar", "x_ar"), ("reb", "x_reb"), ("ast", "x_ast"), ("on", "x_on"))},
                        av=None if mm is None or "av_gp" not in mm.index or pd.isna(mm.av_gp) else dict(
                            gp=int(mm.av_gp), season=int(mm.av_season), cur=bool(mm.av_cur),
                            **{c: [round(float(mm[f"av_{c}"]), 1), round(float(mm[f"av_{c}10"]), 1)] for c in ("pts", "reb", "ast", "fg3m")},
                            **({t: [int(mm[f"av_{t}"]), int(mm[f"av_{t}10"]), int(mm.av_n10)] for t in ("dd", "td")} if "av_dd" in mm.index and pd.notna(mm.av_dd) else {})),
                        t3=None if mm is None or "t3_gp" not in mm.index or pd.isna(mm.t3_gp) else [
                            round(float(mm.t3_l5), 1), round(float(mm.t3_szn), 2), int(mm.t3_gp), [int(v) for v in str(mm.t3_five).split(",") if v != ""],
                            round(float(mm.t3_m5), 1), round(float(mm.t3_mszn), 2), round(float(mm.t3_min5), 1), round(float(mm.t3_minszn), 1)],
                        pp=None if mm is None or pd.isna(mm.p_play) else round(float(mm.p_play), 3),
                        kc=None if mm is None or "kc" not in mm.index or not isinstance(mm.kc, dict) else mm.kc,
                        nm=None if mm is None or "nm_gain" not in mm.index or pd.isna(mm.nm_gain) or mm.nm_gain < 2 else [round(float(mm.nm_gain), 1), round(float(mm.e_min_usual), 1)],
                        bx=None if mm is None or "bx" not in mm.index or not isinstance(mm.bx, dict) else mm.bx,
                        sh=None if mm is None or "sh_f3" not in mm.index or pd.isna(mm.sh_f3) else [round(float(mm.sh_f3), 3), round(float(mm.sh_ft), 3)],
                        d={mode: dists[mode].get(k, {}) for mode in ("vegas", "blind")}))
    return out


def render(payload):
    data = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    return TEMPLATE.replace("__FONTS__", report.FONTS).replace("__CSS__", report.BASE_CSS).replace("__DATA__", data)


TEMPLATE = r"""<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>NBA Sim Sheet</title>
__FONTS__<style>
__CSS__
.gmsw{display:inline-flex;background:var(--sunk);border-radius:8px;padding:3px;margin-right:auto;margin-left:6px}
.gmsw button{border:0;background:none;padding:4px 11px;border-radius:6px;cursor:pointer;font-weight:600;font-size:12.5px;color:var(--muted)}
.gmsw button[aria-pressed="true"]{background:var(--surface);color:var(--ink);box-shadow:0 1px 2px rgba(0,0,0,.12)}
.cell b{font-weight:600}
.cell{border-radius:6px}.t td.cell,.t td.hm{background-clip:padding-box;border:2px solid transparent}
.exp3{font-family:var(--body);font-size:10.5px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#F2C14E;border:1px solid currentColor;border-radius:4px;padding:1px 5px;margin-left:6px;vertical-align:3px}
.lad{border-top:1px solid var(--faint);padding:10px 0}.ladh{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 8px}
.ladc{display:inline-block;border:1px solid var(--faint);border-radius:999px;padding:0 8px;font-size:11.5px;color:var(--muted);white-space:nowrap}.ladc.soft{color:var(--ink);border-color:color-mix(in srgb,var(--good) 50%,transparent)}
.ladr{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}.lru{border:1px solid var(--faint);border-radius:8px;padding:3px 9px;font-size:13px;background:var(--sunk);white-space:nowrap}.lru i{font-style:normal;color:var(--muted);margin-left:4px}
.ladbody{min-width:0}.lgr{position:sticky;top:var(--tbh,0px);z-index:9;display:flex;gap:6px;overflow-x:auto;padding:8px 0;background:var(--surface);scrollbar-width:none;-webkit-overflow-scrolling:touch}.lgr::-webkit-scrollbar{display:none}.lgr button{flex:none;border:1px solid var(--faint);background:none;color:var(--ink);border-radius:999px;padding:7px 12px;font:600 13px var(--body);cursor:pointer;white-space:nowrap}.lgr button i{font-style:normal;font-weight:500;color:var(--muted);margin-left:2px}.lgr button[aria-pressed="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink)}.lgr button[aria-pressed="true"] i{color:inherit;opacity:.75}@media(min-width:861px){.lgr{flex-wrap:wrap}}
.ladr .lru{max-width:100%;white-space:normal}.lmv{font-style:normal;font-size:10.5px;font-weight:800;letter-spacing:.03em;border:1px solid currentColor;border-radius:4px;padding:0 4px;margin-left:4px;white-space:nowrap}.lmv.pin{color:#C084FC}.lmv.cons{color:#2DD4BF}.lmv.cons.up{background:rgba(45,212,191,.14)}.lmv.cons.both{background:#2DD4BF;color:#06231f;border-color:#2DD4BF}.lmv.cons.odds{color:#E0A458}
.vtag.cmv{font-size:11px;font-weight:700;border:1px solid currentColor;border-radius:999px;padding:0 7px;white-space:nowrap;color:#2DD4BF;background:none}.vtag.cmv.up{background:rgba(45,212,191,.14)}.vtag.cmv.both{background:#2DD4BF;color:#06231f;border-color:#2DD4BF}.vtag.cmv.odds{color:#E0A458}
.lsel{font:700 13px var(--body);color:var(--ink);background:var(--surface);border:1px solid var(--faint);border-radius:6px;padding:1px 2px;cursor:pointer}
.lru .ledge{color:var(--good);font-weight:700;margin-left:4px}
.lru .lnv{font-size:11px;font-weight:600;padding:1px 6px;border-radius:9px;background:color-mix(in srgb,var(--good) 16%,transparent);margin-left:4px;white-space:nowrap}
.lru .lmix{font-size:11px;font-weight:600;padding:0 5px;border-radius:4px;margin-left:4px;white-space:nowrap;cursor:help;color:var(--ink)}.lru .lmix.up{background:color-mix(in srgb,var(--good) 20%,transparent);border:1px solid color-mix(in srgb,var(--good) 55%,transparent)}.lru .lmix.dn{background:color-mix(in srgb,var(--bad) 18%,transparent);border:1px solid color-mix(in srgb,var(--bad) 55%,transparent)}.lru .lmix.fd{background:color-mix(in srgb,var(--muted) 14%,transparent);border:1px solid color-mix(in srgb,var(--muted) 45%,transparent);color:var(--muted)}.ladsw.lmixsw{flex-wrap:wrap;align-items:center}.lmixl{font-size:12.5px;color:var(--muted)}
.lmxd{position:relative}.lmxd>summary{list-style:none;cursor:pointer;border:1px solid var(--faint);border-radius:999px;padding:4px 12px;font:600 13px var(--body);color:var(--ink);user-select:none}.lmxd>summary::-webkit-details-marker{display:none}.lmxd[open]>summary{border-color:var(--ink)}
.lmxp{position:absolute;z-index:30;top:calc(100% + 6px);left:0;width:min(560px,92vw);background:var(--surface);border:1px solid var(--faint);border-radius:10px;box-shadow:0 10px 30px rgba(0,0,0,.45);padding:10px}
.lmxq{display:flex;flex-wrap:wrap;gap:6px}.lmxq button{border:1px solid var(--faint);background:none;color:var(--ink);border-radius:999px;padding:3px 10px;font:600 12.5px var(--body);cursor:pointer}.lmxq i{font-style:normal;color:var(--muted)}
.lmxh{margin:8px 0 6px;line-height:1.35}.lmxl{max-height:340px;overflow:auto;overscroll-behavior:contain;border-top:1px solid var(--faint)}
.lmxg0{font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);margin:10px 0 2px}.lmxg0 i{font-style:normal}
.lmxr{display:flex;gap:8px;align-items:flex-start;padding:6px 2px;border-bottom:1px solid color-mix(in srgb,var(--faint) 60%,transparent);cursor:pointer}.lmxr input{margin-top:3px;accent-color:var(--accent);flex:none}
.lmxt{display:flex;flex-direction:column;gap:1px;font-size:13px;line-height:1.3}.lmxt b{font-weight:600}.lmxt small{color:var(--muted);font-size:11.5px}.lmxt small b{color:var(--ink)}.lmxn{font-style:normal;font-size:10.5px;color:var(--muted);border:1px solid var(--faint);border-radius:4px;padding:0 4px}.lmxg{color:var(--good);font-weight:600}.lmxb{color:var(--bad);font-weight:600}
@media (max-width:560px){.lmxd{flex-basis:100%}.lmxp{position:static;width:auto;margin-top:6px;box-shadow:none}}
.lru .lgap{font-size:11px;font-weight:600;padding:0 5px;border-radius:4px;margin-left:4px;white-space:nowrap;cursor:help;color:var(--ink);background:color-mix(in srgb,#38BDF8 24%,transparent);border:1px solid color-mix(in srgb,#38BDF8 60%,transparent)}
.ladgap{border-color:color-mix(in srgb,#38BDF8 70%,transparent)}
.lgapx{margin-top:4px}.lgapx summary{cursor:pointer;padding:2px 0}
.t.bx{margin:6px 0 14px}.t.bx td,.t.bx th{text-align:right;white-space:nowrap}.t.bx td.l,.t.bx th.l{text-align:left}.t.bx .bxp{font-weight:800}.t.bx tr.bxsep td{color:var(--muted);font-size:11px;letter-spacing:.06em;text-transform:uppercase;padding-top:8px}.t.bx tr.bxt td{border-top:1px solid var(--faint);font-weight:700}.bxo{background:rgba(52,199,123,.18);color:var(--good);border-radius:4px;padding:0 4px}.bxos{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:-6px 0 16px}.bxoc{border:1px solid var(--faint);border-radius:999px;padding:2px 9px;font-size:12.5px;white-space:nowrap}.bxoc b{color:var(--good)}.bxoc i{font-style:normal;color:var(--muted)}.bxoc .bxl{font-size:11px;font-weight:600;color:var(--ink);border:1px solid var(--faint);border-radius:4px;padding:0 4px;margin-left:4px;white-space:nowrap}.bxoc .bxl.k{color:var(--good);border-color:color-mix(in srgb,var(--good) 45%,transparent)}.bxoc .bxl.nv{color:var(--good);border-color:transparent;border-radius:9px;background:color-mix(in srgb,var(--good) 16%,transparent)}
@media(max-width:560px){.t.bx td,.t.bx th{padding-left:4px;padding-right:4px}.t.bx td.l{font-size:13px}.bxoc{white-space:normal;line-height:1.7}}
.lbk{font-style:normal;color:var(--muted);margin-left:4px;white-space:nowrap}.lbk.best{color:var(--ink);font-weight:700;text-decoration:none}a.lbk.best{border-bottom:1px dotted var(--muted)}
.ladsw{display:flex;gap:6px;margin:4px 0 8px}.ladsw button{border:1px solid var(--faint);background:none;color:var(--ink);border-radius:999px;padding:4px 12px;font:600 13px var(--body);cursor:pointer}.ladsw button[aria-pressed="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.ladgm{border-top:1px solid var(--faint);padding:10px 0 2px}.ladgh{font-size:14.5px;margin-bottom:2px}.ladgm .lad:first-child{border-top:0}
.ladg{display:grid;column-gap:32px}@media(min-width:900px){.ladg{grid-template-columns:1fr 1fr}}.ladw{border-top:1px solid var(--faint);padding:10px 0 2px}.ladw summary{cursor:pointer;color:var(--muted);font-size:13px}
.mgkey{display:inline-flex;align-items:center;gap:6px;font-size:11.5px;color:var(--muted);white-space:nowrap}
.mgkey i{display:inline-block;width:84px;height:8px;border-radius:4px;background:linear-gradient(90deg,color-mix(in srgb,var(--bad) 55%,transparent),transparent 50%,color-mix(in srgb,var(--good) 55%,transparent))}
.cell small{display:block;color:var(--muted);font-size:11.5px}
.tag{font-size:10.5px;font-weight:700;border-radius:4px;padding:0 4px;margin-left:5px;border:1px solid currentColor;white-space:nowrap;cursor:help}
.tag.arch{color:var(--muted);font-weight:600;border-color:var(--faint)}
.dcp li.lwhy{gap:4px;flex-wrap:wrap;margin:-2px 0 2px 0}.dcp li.lwhy span{margin-left:0;font-size:11px}
.mxw{display:flex;flex-wrap:wrap;gap:3px 6px;margin:2px 0 0 18px}.mxl{font-size:11px;font-weight:700;white-space:nowrap;cursor:help}.mxl i{font-style:normal;font-weight:500;color:var(--muted)}
.mxl.up{color:var(--good)}.mxl.dn{color:var(--bad)}
.drw{display:flex;flex-wrap:wrap;align-items:center;gap:3px 5px;margin:3px 0 0 18px}.drh{font-size:10px;font-weight:700;color:var(--muted);letter-spacing:.03em;cursor:help}.drc{display:inline-flex;align-items:center;gap:3px;font-size:10.5px;font-weight:600;border-radius:999px;padding:0 6px;border:1px solid;white-space:nowrap;cursor:help;margin-left:4px}.drw .drc{margin-left:0}.drc i{font-style:normal;font-weight:700}.drc b{font-weight:800}.drc.drg-tough{color:#2a0707;background:var(--bad);border-color:var(--bad)}.drc.drg-stough{color:#ff6b6b;border-color:var(--bad)}.drc.drg-neutral{color:var(--muted);border-color:var(--faint)}.drc.drg-ssoft{color:var(--good);border-color:var(--good)}.drc.drg-soft{color:#0b2e17;background:var(--good);border-color:var(--good)}
.t3w{display:inline-block;font-size:11.5px;padding:1px 7px;border-radius:999px;border:1px solid var(--faint);margin:1px 4px 1px 0;white-space:nowrap;cursor:help}.t3t td.t3d b{color:var(--good)}.t3t td.t3wc{white-space:normal;min-width:120px}.bdt td.name,.t3t td.name{white-space:normal;min-width:190px}
@media (max-width:640px){.t3t thead{display:none}.t3t,.t3t tbody{display:block}.t3t tr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:4px 6px;padding:10px 0;border-bottom:1px solid var(--faint)}.t3t td{border:0;padding:3px 6px;text-align:left;min-width:0}.t3t td:first-child{display:none}.t3t td.name{grid-column:1/-1;min-width:0;width:auto}.t3t td.t3wc{grid-column:1/-1;order:9;min-width:0}.t3t td[data-l]::before{content:attr(data-l);display:block;font-size:10px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:500;margin-bottom:1px}.t3t td.t3wc::before{display:inline;margin-right:6px}}.t3bar{margin:0 0 6px}
.usw{display:flex;flex-wrap:wrap;gap:2px 10px;margin:2px 0 0 18px}.usl{font-size:11px;color:var(--muted);white-space:nowrap;cursor:help}.usl b{color:var(--ink);font-weight:700}.usl i{font-style:normal}
.mxstrip{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;margin:0 0 10px;padding:8px 10px;border:1px solid var(--faint);border-radius:8px;background:var(--sunk)}
.mxstrip .eyebrow{margin-right:2px}.mxstrip .eyebrow:not(:first-child){margin-left:6px}
.mxs{border:1px solid var(--faint);border-radius:999px;padding:2px 9px;font-size:12.5px;cursor:help}.mxs i{font-style:normal;color:var(--muted);font-size:11.5px;margin-left:3px}
.mxs.up{border-color:color-mix(in srgb,var(--good) 50%,transparent)}.mxs.up b{color:var(--good)}.mxs.dn{border-color:color-mix(in srgb,var(--bad) 45%,transparent)}.mxs.dn b{color:#ff6b6b}
.dva th{padding:4px 2px}.dvs{border:0;background:none;color:inherit;font:inherit;font-size:12px;font-weight:600;cursor:pointer;padding:2px 4px;border-radius:4px;white-space:normal;line-height:1.15}.dvs.on{background:var(--ink);color:var(--bg)}
.tag.q{color:#F2C14E} .tag.out{color:var(--r2)}
.lean{font-size:11px;font-weight:700;margin-left:6px;white-space:nowrap;cursor:help}
.g1{color:var(--g1)!important} .g2{color:var(--g2)!important} .g3{color:var(--g3)!important}
.r1{color:var(--r1)!important} .r2{color:var(--r2)!important} .r3{color:var(--r3)!important}
.hm.g1{background:color-mix(in srgb,var(--g1) 12%,transparent)} .hm.g2{background:color-mix(in srgb,var(--g2) 22%,transparent)} .hm.g3{background:color-mix(in srgb,var(--g3) 34%,transparent)}
.hm.r1{background:color-mix(in srgb,var(--r1) 12%,transparent)} .hm.r2{background:color-mix(in srgb,var(--r2) 22%,transparent)} .hm.r3{background:color-mix(in srgb,var(--r3) 34%,transparent)}
.plink .caret{display:inline-block;width:12px;color:var(--muted);font-size:11px}
.plink.open{color:var(--sel)}
tr.opened td{background:color-mix(in srgb,var(--sel) 8%,transparent)}
tr.xrow td{background:color-mix(in srgb,var(--sel) 5%,transparent);padding:12px 14px 16px;white-space:normal}
.slider{display:grid;gap:12px;max-width:860px}
.sl-top{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center}
.sl-row{display:flex;align-items:center;gap:10px}
.sl-row label{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:600}
.sl-row input[type=range]{flex:1;accent-color:var(--sel);height:28px;min-width:120px}
.sl-step{border:1px solid var(--faint);background:var(--surface);color:var(--ink);border-radius:6px;width:30px;height:30px;cursor:pointer;font-size:16px}
.sl-val{font-family:var(--display);font-size:26px;min-width:64px;text-align:right}
.sl-out{display:grid;grid-template-columns:auto minmax(80px,1fr) auto;gap:14px;align-items:center}
.sl-side{display:grid}
.sl-side span{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.07em;font-weight:600}
.sl-side b{font-family:var(--display);font-size:34px;line-height:1;color:var(--ink)}
.sl-side em{font-style:normal;color:var(--muted);font-size:14px}
.sl-side.under{text-align:right}
.sl-meter{height:12px;border-radius:6px;overflow:hidden;display:flex;gap:2px;background:var(--sunk)}
.sl-meter i{display:block;height:100%}
.sl-meter .f-g1{background:var(--g1)} .sl-meter .f-g2{background:var(--g2)} .sl-meter .f-g3{background:var(--g3)}
.sl-meter .f-r1{background:var(--r1)} .sl-meter .f-r2{background:var(--r2)} .sl-meter .f-r3{background:var(--r3)} .sl-meter .f-n{background:var(--whisker)}
.noline{font-size:12.5px;color:#F2C14E}
.nsm-top{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;margin:0 0 12px}.nsm-seg{margin:0}
.nsm-arr{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:-4px 0 12px}.nsm-arr button{border:1px solid var(--faint);background:none;color:var(--ink);border-radius:999px;padding:4px 11px;font:600 12.5px var(--body);cursor:pointer}.nsm-arr button[aria-pressed="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.nsm-arn{font-size:12.5px;color:var(--muted)}.nsm-ar{font-size:11px;font-weight:600;color:var(--muted);border:1px solid var(--faint);border-radius:999px;padding:0 6px;margin-left:5px}.nsm-df{margin:0 2px}
.nsm-key{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12.5px}.nsm-key i{display:inline-block;width:11px;height:11px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.nsm-b{border-top:1px solid var(--faint);padding:12px 0 6px}.nsm-b:first-of-type{border-top:0}.nsm-b h3{margin:0 0 6px}.nsm-b h3 small{font-family:var(--body);font-weight:400;font-size:13px;color:var(--muted);letter-spacing:0}
.nsm-chips{display:flex;flex-wrap:wrap;gap:5px;margin-bottom:10px}
.nsm-row{display:grid;gap:14px 22px;grid-template-columns:minmax(0,1fr)}
@media(min-width:760px){.nsm-row{grid-template-columns:minmax(0,1.15fr) minmax(250px,.85fr);align-items:start}.nsm-pc{position:sticky;top:calc(var(--tbh,0px) + 8px)}.nsm-pl{max-height:min(640px,calc(100vh - var(--tbh,0px) - 70px));overflow-y:auto}}
.nsm-mapc{display:grid;gap:8px;min-width:0;align-content:start}
.nsm-svg{width:100%;max-width:460px;display:block;margin:0 auto;background:var(--sunk);border-radius:10px}
.nsm-court rect,.nsm-court circle,.nsm-court path,.nsm-court line{stroke:var(--ink);stroke-width:1;opacity:.45}.nsm-court .hoop{stroke:#ff7a45;stroke-width:1.6;opacity:.9}.nsm-court .bb{stroke-width:2.2;opacity:.8}.nsm-court .arc{stroke-width:1.3;opacity:.75}
.nsm-hit{fill:transparent;cursor:pointer}.nsm-hit:hover{stroke:var(--ink);stroke-opacity:.35}.nsm-hit.on{stroke:var(--ink);stroke-width:1.5}
.nsm-sp{stroke:#fff;stroke-width:1.6;stroke-opacity:.95}.nsm-spk{color:var(--muted);font-size:12px}.nsm-fitl{width:100%;font-size:13px}.nsm-fitl .good{color:var(--good)}.nsm-fitl .bad{color:var(--bad)}.nsm-dm{fill:#F2C14E;stroke:#0b0f14;stroke-width:.7}.nsm-dx{fill:none;stroke:var(--ink);stroke-opacity:.6;stroke-width:.9}
.nsm-k{display:inline-block;width:9px;height:9px;border-radius:50%;margin:0 3px 0 4px;vertical-align:-1px}.nsm-k.m{background:#F2C14E}.nsm-k.x{border:1.2px solid var(--ink);opacity:.7}
.nsm-ci{font-size:12.5px;text-align:center;min-height:18px}.nsm-x{background:none;border:1px solid var(--faint);border-radius:999px;color:var(--muted);font:inherit;font-size:11.5px;padding:0 8px;cursor:pointer;margin-left:4px}
.nsm-list{margin:0;padding:0;list-style:none;display:grid;gap:3px;font-size:13px}.nsm-list b{display:inline-block;min-width:44px}.nsm-list b.up{color:#ff7a5c}.nsm-list b.dn{color:#5aa2ff}
.nsm-sw{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.t.nsm-zt td,.t.nsm-zt th{text-align:right;white-space:nowrap;font-size:12.5px}.t.nsm-zt td.l,.t.nsm-zt th.l{text-align:left}.t.nsm-zt small{color:var(--muted)}.nsm-zt b.up{color:#ff7a5c}.nsm-zt b.dn{color:#5aa2ff}.nsm-zt .good,.nsm-pz .good{color:var(--good);font-weight:700}.nsm-zt .bad,.nsm-pz .bad{color:var(--bad);font-weight:700}
.nsm-sel{font-size:12.5px;display:flex;flex-wrap:wrap;gap:4px 8px;align-items:center;padding:6px 8px;border:1px solid var(--faint);border-radius:8px;background:var(--sunk)}.nsm-pz{display:flex;flex-wrap:wrap;gap:2px 12px;width:100%}.nsm-pz span{white-space:nowrap}
.nsm-ph{font-weight:700;font-size:13.5px;margin-bottom:4px}.nsm-ph small{font-weight:400;color:var(--muted);margin-left:4px}
.nsm-pl{display:grid;gap:2px}.nsm-p{display:grid;gap:4px;text-align:left;background:none;border:1px solid transparent;border-radius:8px;padding:6px 8px;color:var(--ink);cursor:pointer;font:inherit;font-size:13px;width:100%}
.nsm-p:hover{background:var(--sunk)}.nsm-p[aria-pressed="true"]{border-color:var(--accent);background:var(--sunk)}.nsm-pn small{color:var(--muted)}.nsm-ps{font-size:11.5px;color:var(--muted)}.nsm-3pa{white-space:nowrap}.nsm-3pa b{color:var(--ink)}.nsm-3pa i{font-style:normal}.nsm-3pa .nsm-3u{color:var(--good)}.nsm-3pa .nsm-3d{color:var(--bad)}.nsm-3pa small{color:var(--muted);font-size:inherit}
.nsm-zb{display:flex;height:7px;border-radius:4px;overflow:hidden;gap:1px}.nsm-zb i{display:block}
.nsm-fit{font-size:11px;font-weight:600;border:1px solid;border-radius:999px;padding:0 6px;margin-left:5px;white-space:nowrap;cursor:help}.nsm-fit.up{color:var(--good);border-color:color-mix(in srgb,var(--good) 50%,transparent)}.nsm-fit.dn{color:var(--bad);border-color:color-mix(in srgb,var(--bad) 45%,transparent)}
@media(max-width:759px){.nsm-arr{flex-wrap:nowrap;overflow-x:auto;padding-bottom:4px;scrollbar-width:none}.nsm-arr::-webkit-scrollbar{display:none}.nsm-arr button,.nsm-arr span{flex:none}.nsm-pc{order:-1;min-width:0}.nsm-pl{display:flex;gap:6px;overflow-x:auto;padding-bottom:4px;scroll-snap-type:x proximity;-webkit-overflow-scrolling:touch}.nsm-p{flex:none;width:168px;border-color:var(--faint);scroll-snap-align:start}.nsm-pn{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.nsm-pn .nsm-fit{display:none}}
/* Matchups tab (owner 2026-11-21; nba/matchups.py): bands on the sheet's cell number, same greens / reds as the cells */
.mul3{background:color-mix(in srgb,var(--good) 62%,transparent)}.mul2{background:color-mix(in srgb,var(--good) 36%,transparent)}.mul1{background:color-mix(in srgb,var(--good) 17%,transparent)}
.mul0{background:color-mix(in srgb,var(--muted) 8%,transparent)}.muln1{background:color-mix(in srgb,var(--bad) 17%,transparent)}.muln2{background:color-mix(in srgb,var(--bad) 36%,transparent)}.muln3{background:color-mix(in srgb,var(--bad) 62%,transparent)}
.mul3,.muln3{color:#fff}
.mubar{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;margin:0 0 10px}
.muhk{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;margin:0 0 10px}.muhg{display:inline-block;width:120px;height:9px;border-radius:5px;background:linear-gradient(90deg,var(--bad),color-mix(in srgb,var(--bad) 8%,transparent) 45%,transparent 50%,color-mix(in srgb,var(--good) 8%,transparent) 55%,var(--good))}
.muhk-b{border:2px solid var(--ink);border-radius:4px;padding:0 4px}.muhk-d{position:relative;padding-right:9px}.muhk-d::after{content:'';position:absolute;right:0;top:4px;width:6px;height:6px;border-radius:50%;background:#F2C14E}
.muhm{display:grid;gap:14px}.muhm-g{border-top:1px solid var(--faint);padding-top:10px}.muhm-gh{font-weight:700;font-size:14.5px;margin-bottom:6px}.muhm-gh small{font-weight:400;color:var(--muted);margin-left:6px}
.muhm-t{display:grid;gap:10px 22px;grid-template-columns:minmax(0,1fr)}@media(min-width:900px){.muhm-t{grid-template-columns:1fr 1fr}}
.muht-h{font-weight:700;font-size:13px;margin-bottom:4px}.muht-h small{font-weight:400;color:var(--muted)}
table.muht{width:100%;border-collapse:separate;border-spacing:3px}table.muht th{font-size:11px;color:var(--muted);font-weight:600;text-align:center;padding:0 2px}table.muht th.l{text-align:left}
table.muht td{text-align:center;font-weight:700;font-size:12.5px;border-radius:5px;padding:5px 2px;min-width:44px;position:relative;background:var(--sunk);font-variant-numeric:tabular-nums}table.muht td i{font-style:normal;font-weight:500;font-size:10px;opacity:.75}
table.muht td.l{text-align:left;background:none;font-weight:400;padding-left:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:150px}table.muht td.l small{color:var(--muted);margin-left:5px;font-size:11px}
table.muht td.na{color:var(--muted);font-weight:400;background:none}table.muht td.best{box-shadow:inset 0 0 0 2px var(--ink)}table.muht td.dis::after{content:'';position:absolute;top:3px;right:3px;width:6px;height:6px;border-radius:50%;background:#F2C14E;box-shadow:0 0 0 1.5px rgba(10,15,18,.6)}
.mupdf{border:1px solid var(--faint);background:var(--surface);color:var(--ink);border-radius:7px;padding:6px 12px;font-weight:600;font-size:13px;cursor:pointer;margin-left:auto}a.mupdf{text-decoration:none;display:inline-block;margin-left:6px}
.mupdf:disabled{opacity:.6;cursor:wait}
.mukey{display:flex;flex-wrap:wrap;gap:4px;font-size:11.5px}.mukey span{border-radius:4px;padding:1px 7px;color:var(--ink)}
.mugh,.mur{display:grid;grid-template-columns:52px repeat(4,minmax(0,1fr));gap:3px}
.mugh{grid-template-columns:118px 52px repeat(4,minmax(0,1fr));font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);font-weight:700;padding:0 0 4px}
.mugg{display:grid;grid-template-columns:118px minmax(0,1fr);gap:3px;padding:5px 0;border-top:1px solid var(--faint)}
.mugl{font-weight:700;font-size:13px;padding:6px 4px}.mugl small{display:block;color:var(--muted);font-weight:500;font-size:11.5px}
.mugt{display:grid;gap:3px}.mur>b{font-size:12.5px;padding:6px 4px}
.muc{border-radius:5px;padding:5px 7px;font-size:12.5px;line-height:1.35;min-height:28px;color:var(--ink)}
.muc>i{display:none;font-style:normal;font-size:10.5px;font-weight:700;color:var(--muted);text-transform:uppercase;letter-spacing:.05em;margin-right:5px}
.muc .mun{white-space:nowrap}.muc .mup{color:var(--muted);font-size:11px;margin-left:3px}
.mus{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px}
.mus h3,.mudh{font-size:13px;margin:4px 0 6px;letter-spacing:.02em}
table.mut{width:100%;border-collapse:collapse;font-size:12.5px}table.mut th{text-align:left;font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em;padding:4px 6px;border-bottom:1px solid var(--faint)}
table.mut td{padding:4px 6px;border-bottom:1px solid var(--faint)}table.mut td.c{border-radius:4px}table.mut td.n{text-align:right;font-variant-numeric:tabular-nums}
.mutag{display:inline-block;font-size:11px;font-weight:700;border-radius:4px;padding:1px 6px;margin-left:4px;color:var(--ink);border:1px solid color-mix(in srgb,var(--good) 55%,transparent);vertical-align:1px}
.mutag.dis{color:#F2C14E;border-color:currentColor;background:none}
.mud{display:inline-block;width:9px;height:9px;border-radius:50%;margin:0 2px 0 4px;vertical-align:0;border:1px solid color-mix(in srgb,var(--ink) 25%,transparent)}
.mud.best{box-shadow:0 0 0 2px color-mix(in srgb,var(--good) 70%,transparent)}
.mud.mul0{background:color-mix(in srgb,var(--muted) 55%,transparent)}
.lru .thneu{font-size:10.5px;text-transform:uppercase;letter-spacing:.04em;color:var(--bg);background:var(--ink);border-radius:3px;padding:0 4px;margin-left:4px;cursor:help}
.lru.thpk.neu{border-color:var(--ink);box-shadow:inset 3px 0 0 var(--good),0 0 0 1px var(--ink)}.neuc{color:var(--ink)}.ladsw button.ladneu{border-color:var(--ink)}
.mubt td small{display:block}.mubt a{color:inherit;text-decoration:underline dotted;text-underline-offset:3px}
@media (max-width:640px){table.mubt thead{display:none}table.mubt,table.mubt tbody,table.mubt tr,table.mubt td{display:block;width:auto}table.mubt tr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:2px 8px;padding:8px 0;border-bottom:1px solid var(--faint)}table.mubt td{border:0;padding:2px 4px;text-align:left}table.mubt td:nth-child(1),table.mubt td:nth-child(2){grid-column:1/-1}table.mubt td:nth-child(3)::before{content:'Kalshi ';color:var(--muted);font-size:11px}table.mubt td:nth-child(4)::before{content:'HR ';color:var(--muted);font-size:11px}table.mubt td:nth-child(5)::before{content:'Novig ';color:var(--muted);font-size:11px}table.mubt td:nth-child(6)::before{content:'Edge ';color:var(--muted);font-size:11px}table.mubt td:nth-child(8)::before{content:'D chip ';color:var(--muted);font-size:11px}table.mubt td:nth-child(7){grid-column:span 2}}
@media (max-width:640px){.mugh{display:none}.mugg{grid-template-columns:1fr}.mugl{padding:2px 4px}.mur{grid-template-columns:40px minmax(0,1fr) minmax(0,1fr)}.mur>b{grid-row:span 2}.muc>i{display:inline}.mupdf{margin-left:0}.mus{grid-template-columns:1fr}}
.obkbar .seg button{padding:3px 10px;font-size:12.5px}.obkpre{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:0 0 4px}.obkp{border:1px solid var(--faint);background:none;color:var(--ink);border-radius:999px;padding:4px 11px;font-family:inherit;font-weight:600;font-size:12.5px;cursor:pointer}.obkp.top{border-color:color-mix(in srgb,var(--good) 60%,transparent);color:var(--good)}.obkp[aria-pressed="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink)}.obkpr{margin:2px 0 10px;font-size:12.5px;line-height:1.45;color:var(--muted)}.obkpr b{color:var(--ink)}.obkgm{font-weight:700;font-size:14px;margin:14px 0 0;padding-top:8px;border-top:2px solid var(--faint)}.obkgm small{font-weight:400;color:var(--muted);margin-left:6px}
.obk .obg{margin-top:8px}.obgs{font-size:13.5px;margin-bottom:2px}.obgb{margin:4px 0 0 10px;padding-left:8px;border-left:2px solid var(--faint)}.obmore summary{font-size:12px;color:var(--muted);cursor:pointer;margin-top:4px}.obgh{display:flex;flex-wrap:wrap;align-items:baseline;gap:3px 8px;font-size:13px}.obb{font-size:11.5px;font-weight:700;border:1px solid var(--faint);border-radius:4px;padding:0 6px;font-variant-numeric:tabular-nums}
.obr{font-size:11.5px;border-radius:9px;padding:1px 8px;background:color-mix(in srgb,var(--good) 14%,transparent);white-space:nowrap;cursor:help}.obr.neg{background:color-mix(in srgb,var(--bad) 13%,transparent)}.obr b{font-weight:600}.obr i{font-style:normal;color:var(--muted);margin-left:3px}.obr i::after{content:' bets'}
.lbkt{font-size:10.5px;font-weight:800;letter-spacing:.02em;color:#14163a;background:#A5B4FC;border-radius:4px;padding:1px 6px;margin-left:5px;white-space:nowrap;cursor:help}.obgh .lbkt{margin-left:0}
.lru.obl b.lbk,.lru.obl a.lbk{font-style:normal;margin-left:6px}.lru .obneg{color:var(--bad);font-weight:700;margin-left:4px}
@media (max-width:640px){.obkbar{gap:6px 8px}.obkbar .mupdf{margin-left:0}}
/* Odds buckets filters folded under one line (2026-12-30) */
.obkfd{margin:0 0 10px;border:1px solid var(--faint);border-radius:8px;padding:0 10px}.obkfd>summary{cursor:pointer;padding:8px 0;font-size:13px;color:var(--muted)}.obkfd>summary b{color:var(--ink);font-weight:500;margin-left:4px}.obkfd[open]>summary{border-bottom:1px solid var(--faint);margin-bottom:8px}.obkfd .mubar{margin:0 0 8px}
</style>
<div class="wrap">
  <header>
    <div><div class="eyebrow" id="sub"></div><h1>NBA Sim Sheet</h1></div>
    <div class="tabs" role="tablist" aria-label="View">
      <button role="tab" data-view="games">Games</button>
      <button role="tab" data-view="board">Player board</button>
      <button role="tab" data-view="dvp">Defense vs position</button>
      <button role="tab" data-view="mu">Matchups</button>
      <button role="tab" data-view="ladders">Ladders</button>
      <button role="tab" data-view="buckets">Odds buckets</button>
      <button role="tab" data-view="parlays">Parlays</button>
    </div>
  </header>
  <main id="main"></main>
  <footer><details class="fhow"><summary>How these numbers are made</summary><p>Each game is simulated thousands of times. Minutes come from recent games (with a trend toward the latest), the current roster and the injury report; players ruled out are removed and their minutes go to teammates by role. Per-minute production is recency-weighted and pulled toward position averages for small samples; the opponent's defense vs the player's position and the game's pace adjust it. <b>With Vegas</b> scales each team's players to the points implied by the spread and total; <b>Market-blind</b> uses each team's own scoring and defense instead. Medians are the coin-flip number; ranges show 8 in 10 games. Tap a name to slide any line. Q / DTD = questionable / day-to-day (projected to play).</p></details></footer>
</div>
<div id="tip" hidden></div>
<script type="application/json" id="data">__DATA__</script>
<script>
__JS__</script>
"""
# The page script lives in nba/page.js (owner 2026-10-23: scripts out of Python strings); pasted in at build so
# each dated page stays self-contained.
TEMPLATE = TEMPLATE.replace("__JS__", open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "page.js"), encoding="utf-8").read())

