"""Read a local PIPENET Transient 1.11 result set or ZIP, without extracting files."""
import argparse
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import BadZipFile, Path as ZipPath, ZipFile


# The XDSET units are quantities ("pressure"), not display units. Check both sources.
UNITS = {
    "Pressure": ("bar-g", "bar G"), "Length": ("metres", "metres"),
    "Volume": ("litres", "litres"), "Time": ("sec", "seconds"),
    "Force": ("newtons", "Newtons"),
}
FIELDS = {
    "Max-min-pressure-pipes": "Component|Label|Max. pressure|Time|Position|Min. pressure|Time|Position",
    "Max-min-result-nodes": "Component|Label|Max. pressure|Time|Min. pressure|Time|Max. cavity|Time",
    "Max-min-pressure-others": "Component|Label|Max. inlet pressure|Time|Min. inlet pressure|Time|Max. outlet pressure|Time|Min. outlet pressure|Time",
    "First-max-cavity": "Component|Label|Time of first cavity|Position of first cavity|Maximum cavity at grid|Position|Time|Maximum cavity in Pipe|Void fraction|Time",
    "Simple-forces": "Label|Max.|Time|Min.|Time",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(text):
    value = float(text)
    require(math.isfinite(value), f"非有限值 {text}")
    return value


def indexed_rows(xml, name, expected):
    """Match by native labels. Refuse partial output or a changed column order."""
    tables = xml.findall(f'.//TABLE[@name="{name}"]')
    if not tables and not expected:
        return {}
    require(len(tables) == 1, f"{name} 缺失或重复")
    fields = [f.get("name") for f in tables[0].findall("FIELD")]
    require(fields == FIELDS[name].split("|"), f"{name} 列定义不匹配")
    rows = {}
    for tr in tables[0].iter("TR"):
        row = [cell.text for cell in tr]
        require(len(row) == len(fields), f"{name} 行宽异常")
        label = row[fields.index("Label")]
        require(label and label not in rows, f"{name} 标识空缺或重复 {label}")
        rows[label] = row
    require(len(expected) == len(rows) and set(expected) == set(rows), f"{name} 与 SDF 对象不匹配")
    return rows


def native_status(model, xml, out):
    info = {x.get("name"): x.get("value") for x in xml.findall("INFO")}
    require(info.get("Calculator") == "Transient" and info.get("Version") == "1.11.0",
            "仅核验过 Transient 1.11.0 的 XDSET")
    title = (model.findtext(".//Title") or "").strip()
    require(title and title == (info.get("Title-1") or "").strip() and
            re.search(r"(?m)^[ \t]*TITL," + re.escape(title) + r"[ \t\r]*$", out),
            "SDF、OUT、XML 标题缺失或不一致")
    status = re.findall(r"END OF VALIDATION:\s*(\d+) ERROR\(S\),\s*(\d+) WARNING", out)
    require(len(status) == 1 and int(status[0][0]) == 0, f"输入检查异常 {status}")
    require(re.search(r"Attempting calculation of an initial steady state\s+Calculation successful\.", out)
            and "Successful completion of the simulation." in out, "缺少初稳或瞬态成功标志")
    for key, (sdf_unit, out_unit) in UNITS.items():
        unit = model.find(f".//{key}-unit")
        require(unit is not None and unit.get("unit") == sdf_unit and
                re.search(rf"(?m)^ +{key} unit is +{out_unit}\s*$", out),
                f"{key} 单位未核实，仅支持 {out_unit}")
    count = re.search(r"(\d+) pipes\s+\((\d+) short,\s*(\d+) elastic\)", out)
    require(count, "OUT 缺少管段分类")
    total, short, elastic = map(int, count.groups())
    require(total == short + elastic == len(model.findall(".//Pipe")) > 0, "OUT 管段数不符")
    return {"solver": info["Version"], "warnings": int(status[0][1]),
            "pipes": total, "short": short, "elastic": elastic}


def pressure_pair(row, start, minimum=None):
    if minimum is None:
        minimum = start + 2
    return {"max_MPag": round(number(row[start]) / 10, 10), "t_max_s": number(row[start + 1]),
            "min_MPag": round(number(row[minimum]) / 10, 10), "t_min_s": number(row[minimum + 1])}


def extrema(items):
    if not items:
        return None
    return {"high": max(items, key=lambda x: x["max_MPag"]),
            "low": min(items, key=lambda x: x["min_MPag"])}


def check_envelope(result, out):
    groups = [result[k] for k in ("pipe", "node", "valve", "other_device") if result[k]]
    high = max(group["high"]["max_MPag"] for group in groups)
    low = min(group["low"]["min_MPag"] for group in groups)
    for label, value in (("Maximum", high), ("Minimum", low)):
        summary = re.findall(rf"{label} pressure is\s+([0-9.E+-]+) bar G", out)
        # The observed OUT summary prints six significant digits, fewer than XDSET.
        require(len(summary) == 1 and math.isclose(number(summary[0]) / 10, value,
                                                  rel_tol=6e-6, abs_tol=1e-7),
                f"OUT 与 XML 全网极值不一致或缺少 {label}，核查输出组与打印精度")
    result["network"] = {"max_MPag": high, "min_MPag": low}


def component_results(model, xml, result, include_sides):
    devices = [x for x in model.iter() if x.get("input") and x.tag != "Pipe"]
    rows = indexed_rows(xml, "Max-min-pressure-others", [x.attrib["label"] for x in devices])
    nodes = indexed_rows(xml, "Max-min-result-nodes", [x.attrib["label"] for x in model.iter("Node")])
    ends = []
    for device in devices:
        tag = device.attrib["label"]
        row = rows[tag]
        for side, start in (("input", 2), ("output", 6)):
            node = device.attrib[side]
            pressures = pressure_pair(row, start)
            point = pressure_pair(nodes[node], 2)
            for key in ("max_MPag", "min_MPag"):
                require(abs(pressures[key] - point[key]) <= 1e-5, f"{tag} {side} 与节点 {node} 极值不符")
            ends.append(dict(tag=tag, kind=row[0], side=side, node=node, **pressures))
    result["node"] = extrema([dict(node=label, **pressure_pair(row, 2)) for label, row in nodes.items()])
    result["valve"] = extrema([s for s in ends if s["kind"] in ("VALV", "NRTV")])
    result["other_device"] = extrema([s for s in ends if s["kind"] not in ("VALV", "NRTV")])
    if include_sides:
        result["sides"] = ends


def cavity_results(rows, end):
    hits = []
    for label, row in rows.items():
        if all(x == "NaN" for x in row[2:7]):
            continue
        hits.append(dict(pipe=label, first_s=number(row[2]), first_x_m=number(row[3]),
                         grid_max_L=number(row[4]), grid_x_m=number(row[5]), grid_t_s=number(row[6])))
    if not hits:
        return {"pipes_with_cavity": 0}
    first = min(x["first_s"] for x in hits)
    return {"pipes_with_cavity": len(hits), "first_s": first,
            "first_locations": [x for x in hits if x["first_s"] == first],
            "largest_grid": max(hits, key=lambda x: x["grid_max_L"]),
            "grid_peaks_at_end": [x for x in hits if math.isclose(x["grid_t_s"], end, abs_tol=1e-7)]}


def read_case(sdf, include_sides=False):
    """Read siblings from a filesystem directory or from the same ZIP member directory."""
    def sibling(ext):
        return sdf.parent / (sdf.stem + ext)

    model = ET.fromstring(sdf.read_bytes())
    lib = model.find(".//User-lib")
    require(lib is not None and lib.get("file") == sdf.stem + ".slf", "需核实同目录同名相对 SLF 引用")
    require(ET.fromstring(sibling(".slf").read_bytes()).tag == "Library", "SLF 库格式异常")
    xml = ET.fromstring(sibling(".xml").read_bytes())
    out = sibling(".out").read_bytes().decode("gb18030", errors="replace")
    result = native_status(model, xml, out)
    params = {p.get("name"): p.get("value") for p in xml.iter("PARAM")}
    timing = model.find(".//Time-parameters")
    require(timing is not None, "SDF 无时窗")
    dt = number(params["Program-determined time step"])
    interval = number(params["Time step for output"])
    end = number(timing.attrib["end-time"])
    start = number(timing.attrib["start-time"])
    require(0 < dt <= end - start and interval > 0, "步长或时窗异常")
    clock = re.search(r"(?m)^\s*TIME,([^,]+),([^,]+),([^,]+),", out)
    require(clock and all(math.isclose(number(x), y, rel_tol=1e-6)
                          for x, y in zip(clock.groups(), (start, end, interval))),
            "OUT 时窗或输出间隔与 SDF、XML 不符")
    if timing.get("variable-time-step") == "0" and number(timing.get("user-time-step", "0")) > 0:
        require(math.isclose(number(timing.get("user-time-step")), dt, rel_tol=1e-6), "指定与实际步长不一致")
    result.update(case=sdf.stem, dt_s=dt, output_s=interval, model_start_s=start, model_end_s=end,
                  res_present=sibling(".res").is_file())
    labels = [x.attrib["label"] for x in model.iter("Pipe")]
    pipes = indexed_rows(xml, "Max-min-pressure-pipes", labels)
    points = [dict(pipe=label, max_x_m=number(row[4]), min_x_m=number(row[7]),
                   **pressure_pair(row, 2, 5)) for label, row in pipes.items()]
    result["pipe"] = extrema(points)
    component_results(model, xml, result, include_sides)
    check_envelope(result, out)
    result["vapour_enabled"] = params["Vapour cavitation"] == "1"
    if result["vapour_enabled"]:
        result["vapour_MPag"] = round(number(params["Vapour pressure"]) / 10, 10)
        fluid = model.find(".//Transient-fluid")
        ambient = model.find(".//Ambient-conditions")
        require(fluid is not None and ambient is not None, "缺少汽化压力或环境基准")
        vapour_pa = number(fluid.attrib["vapour-pressure"])
        air_pa = number(ambient.attrib["air-pressure"])
        require(math.isclose((vapour_pa - air_pa) / 1e6, result["vapour_MPag"], abs_tol=1e-6),
                "SDF 汽化绝压与 XML 汽化表压不一致")
        result["cavity"] = cavity_results(indexed_rows(xml, "First-max-cavity", labels), end)
    forces = indexed_rows(xml, "Simple-forces", [x.attrib["label"] for x in model.iter("Simple-force")])
    require(bool(forces) == (params["Forces calculated"] == "1"), "力计算状态与 Simple-forces 不符")
    result["force_count"] = len(forces)
    result["force_abs_peak"] = max(
        (dict(label=tag, signed_kN=number(row[i]) / 1000, t_s=number(row[i+1]))
         for tag, row in forces.items() for i in (1, 3)),
        key=lambda x: abs(x["signed_kN"]), default=None)
    return result


def report(sdf, sides):
    try:
        result = read_case(sdf, sides)
    except (OSError, BadZipFile, ET.ParseError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"case": sdf.stem, "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return 2 if result["warnings"] else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="同名结果组的 .sdf 或原生算例 ZIP")
    parser.add_argument("--case", help="仅选择 ZIP 内一个算例名，不含扩展名")
    parser.add_argument("--sides", action="store_true", help="附全部元件双侧极值")
    args = parser.parse_args()
    if args.source.suffix.lower() == ".sdf" and not args.case:
        return report(args.source, args.sides)
    if args.source.suffix.lower() != ".zip":
        parser.error("请输入 .sdf 或 .zip，--case 仅用于 ZIP")
    try:
        with ZipFile(args.source) as archive:
            names = archive.namelist()
            require(len(set(names)) == len(names), "ZIP 内存在重名成员")
            entries = [n for n in names if n.lower().endswith(".sdf")
                       and (not args.case or Path(n).stem == args.case)]
            require(entries and (not args.case or len(entries) == 1), "ZIP 里找不到唯一匹配的模型或无 SDF")
            require(len({Path(n).stem for n in entries}) == len(entries), "多目录算例重名，请分别读取")
            codes = [report(ZipPath(archive, name), args.sides) for name in sorted(entries)]
            return 1 if 1 in codes else max(codes)
    except (OSError, BadZipFile, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
