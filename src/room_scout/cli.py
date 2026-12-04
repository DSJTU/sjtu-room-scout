"""Command line entry point: serve the browser app or query from a terminal."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import uvicorn

from room_scout import __version__
from room_scout.api import create_app
from room_scout.campus import CampusClient
from room_scout.contract import CampusAvailability, CampusBoard, CampusDirectory
from room_scout.query import AvailabilityQuery, RequestError, parse_query
from room_scout.scout import Scout
from room_scout.sections import SECTIONS
from room_scout.store import MemoryState, SqliteState, StateStore, default_state_path

STATE_TEXT = {"class": "课", "closed": "关", "free": "空"}


def _configure_windows_output() -> None:
    """Write redirected CLI output as UTF-8 on Windows.

    The Windows console uses PEP 528, but a redirected stdout/stderr can fall
    back to the active legacy code page. Chinese command output must not fail
    just because it is piped to a file.
    """
    if sys.platform != "win32":
        return
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        is_tty = getattr(stream, "isatty", lambda: True)()
        reconfigure = getattr(stream, "reconfigure", None)
        if is_tty or reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass


def _duration(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    if hours and rest:
        return f"{hours} 小时 {rest} 分"
    if hours:
        return f"{hours} 小时"
    return f"{rest} 分"


def _store(value: str) -> StateStore:
    if value == ":memory:":
        return MemoryState()
    return SqliteState(Path(value).expanduser())


def _client(args: argparse.Namespace) -> CampusClient:
    return CampusClient(base_url=args.base_url, store=_store(args.state))


def _network_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--state",
        default=str(default_state_path()),
        help="SQLite cache file, or :memory: (default: %(default)s)",
    )
    parser.add_argument(
        "--base-url",
        default="https://ids.sjtu.edu.cn",
        help="Campus information site (default: %(default)s)",
    )


def _query_params(args: argparse.Namespace) -> dict[str, str]:
    params: dict[str, str] = {
        "requireClassAfter": "0" if args.no_require_class_after else "1",
        "roomKind": args.kind,
    }
    if args.campus:
        params["campuses"] = ",".join(str(item) for item in args.campus)
    if args.building:
        params["buildings"] = ",".join(str(item) for item in args.building)
    if args.start:
        params["start"] = args.start
    if args.minutes is not None:
        params["minutes"] = str(args.minutes)
    if args.margin is not None:
        params["minFreeAfter"] = str(args.margin)
    if args.max_occupancy is not None:
        params["maxOccupancy"] = str(args.max_occupancy)
    if args.min_seats is not None:
        params["minSeats"] = str(args.min_seats)
    if args.limit is not None:
        params["limit"] = str(args.limit)
    return params


def _filter_text(query: AvailabilityQuery) -> str:
    parts = [
        "结束后必须有课" if query.require_class_after else "结束后不要求有课",
        f"余量至少 {query.min_free_after} 分钟",
    ]
    if query.max_occupancy is not None:
        parts.append(f"人数不超过 {query.max_occupancy}")
    if query.min_seats is not None:
        parts.append(f"座位数不少于 {query.min_seats}")
    kind = {"any": "不限", "study": "官方自习室", "plain": "普通空教室"}[query.room_kind]
    return f"筛选：{'，'.join(parts)}；教室类型：{kind}。"


def _print_availability(payload: CampusAvailability, query: AvailabilityQuery) -> None:
    if payload.get("error"):
        print(f"教学楼来源不可用：{payload['error']}", file=sys.stderr)
        print("这不代表没有空教室。", file=sys.stderr)
        return
    window = payload["window"]
    week = payload["week"]
    print(
        f"今天 {payload['date']}，"
        + (f"第 {week} 教学周，" if week is not None else "教学周未知，")
        + f"时间窗 {window['start']}–{window['end']}。"
    )
    print(_filter_text(query))
    print(f"共 {payload['total']} 间符合条件的教室。")
    for room in payload["rooms"]:
        payload_text = room["nextLabel"]
        if room["nextCourse"]:
            payload_text += f" {room['nextCourse']}"
        markers = "，自习室" if room["study"] else ""
        seats = f"；{room['seats']} 座" if room["seats"] is not None else ""
        occupancy = f"；{room['occupancy']} 人" if room["occupancy"] is not None else "；人数未知"
        print(
            f"- {room['buildingName']} · {room['name']}（{room['floor']}{markers}）："
            f"可用到 {room['freeUntil']}（余 {_duration(room['freeMinutes'])}）；"
            f"{payload_text}{seats}{occupancy}"
        )
    for warning in payload["warnings"]:
        print(f"注意：{warning}")
    missing = [
        item["name"]
        for item in payload["buildings"]
        if not item["courseData"] and not item.get("error")
    ]
    if missing:
        print("没有校方课表数据、不参与筛选：" + "、".join(missing) + "。")
    if payload["truncated"]:
        print(f"只显示前 {len(payload['rooms'])} 间；用 --limit 调整。")


def _print_board(payload: CampusBoard) -> None:
    week = payload.get("week")
    print(
        f"{payload['campusName']} · {payload['name']}，"
        f"校方数据日期 {payload.get('sourceDate') or '未知'}，"
        + (f"第 {week} 教学周，" if week is not None else "教学周未知，")
        + f"{payload['roomCount']} 间教室。"
    )
    print("节次开始时间：" + "、".join(f"{item.index}={item.start_clock}" for item in SECTIONS))
    if not payload["courseData"]:
        print("校方没有这栋楼的课表数据，下面的「空」不代表可用。")
    for room in payload["rooms"]:
        states = " ".join(STATE_TEXT[state] for state in room["states"])
        occupancy = f"{room['occupancy']} 人" if room["occupancy"] is not None else "人数未知"
        marker = "（自习室）" if room["study"] else ""
        seats = f"、{room['seats']} 座" if room["seats"] is not None else ""
        print(f"{room['name']}{marker} {states} · {occupancy}{seats}")
    courses = [
        f"{room['name']} {course['start']}–{course['end']} {course['name']}"
        + (f"（{course['teacher']}）" if course["teacher"] else "")
        + (f"，{course['weeks']} 周" if course["weeks"] else "")
        for room in payload["rooms"]
        for course in room["courses"]
    ]
    if courses:
        print("课程明细：")
        for line in courses:
            print(line)


async def _free(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        scout = Scout(client)
        query = parse_query(_query_params(args), scout.now())
        payload = await scout.availability(query)
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            _print_availability(payload, query)
        return 2 if payload.get("error") else 0
    except RequestError as exc:
        print(f"参数错误：{exc}", file=sys.stderr)
        return 1
    finally:
        await client.aclose()


def _print_directory(data: CampusDirectory) -> None:
    if data.get("error"):
        print(f"教学楼来源不可用：{data['error']}", file=sys.stderr)
        return
    for campus in data["campuses"]:
        buildings = "、".join(f"{item['id']}={item['name']}" for item in campus["buildings"])
        print(f"{campus['id']}={campus['name']}：{buildings}")


async def _directory(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        payload = await Scout(client).directory()
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            _print_directory(payload)
        return 2 if payload.get("error") else 0
    finally:
        await client.aclose()


async def _board(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        scout = Scout(client)
        payload = await scout.board(args.building, refresh_capacity=args.refresh_capacity)
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 2 if payload.get("error") else 0
        if payload.get("error"):
            print(f"教学楼来源不可用：{payload['error']}", file=sys.stderr)
            return 2
        _print_board(payload)
        return 0
    except RequestError as exc:
        print(f"参数错误：{exc}", file=sys.stderr)
        return 1
    finally:
        await client.aclose()


def _sections(_: argparse.Namespace) -> int:
    for item in SECTIONS:
        print(f"{item.index:2d} {item.start_clock}–{item.end_clock}")
    return 0


def _serve(args: argparse.Namespace) -> int:
    store = _store(args.state)
    client = CampusClient(base_url=args.base_url, store=store)
    app = create_app(
        client=client,
        web_dist=Path(args.web_dist).expanduser() if args.web_dist else None,
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="room-scout",
        description="Find free classrooms on the SJTU campus, today.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="serve the API and the built browser app")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--web-dist", default=None, help="built browser directory")
    serve.add_argument("--log-level", default="info")
    _network_args(serve)
    serve.set_defaults(handler=_serve)

    free = sub.add_parser("free", help="list rooms free for a time window")
    free.add_argument("--campus", type=int, action="append", help="campus id; repeatable")
    free.add_argument("--building", type=int, action="append", help="building id; repeatable")
    free.add_argument("--start", help="HH:mm; defaults to now")
    free.add_argument("--minutes", type=int, help="window length; default 120")
    free.add_argument("--margin", type=int, help="free minutes required after the window")
    free.add_argument("--max-occupancy", type=int, help="current people at most")
    free.add_argument("--min-seats", type=int, help="seat capacity at least")
    free.add_argument("--kind", choices=["any", "study", "plain"], default="any")
    free.add_argument("--limit", type=int, help="rows to print; default 40")
    free.add_argument(
        "--no-require-class-after",
        action="store_true",
        help="allow rooms with no later class (and no proof they stay open)",
    )
    free.add_argument("--json", action="store_true")
    _network_args(free)
    free.set_defaults(handler=lambda args: asyncio.run(_free(args)))

    board = sub.add_parser("board", help="show one building's full day matrix")
    board.add_argument("--building", type=int, required=True)
    board.add_argument("--refresh-capacity", action="store_true")
    board.add_argument("--json", action="store_true")
    _network_args(board)
    board.set_defaults(handler=lambda args: asyncio.run(_board(args)))

    directory = sub.add_parser("directory", help="list campuses and buildings")
    directory.add_argument("--json", action="store_true")
    _network_args(directory)
    directory.set_defaults(handler=lambda args: asyncio.run(_directory(args)))

    sections = sub.add_parser("sections", help="print the 14-section timetable")
    sections.set_defaults(handler=_sections)

    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_windows_output()
    parser = build_parser()
    args = parser.parse_args(argv)
    handler: Any = args.handler
    result = handler(args)
    return int(result) if result is not None else 0


if __name__ == "__main__":
    raise SystemExit(main())
