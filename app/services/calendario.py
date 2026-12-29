"""Geometria do calendário mensal. Puro: usado pelo cliente 2.0 e pela tela local legada."""
from calendar import Calendar
from datetime import date


def calendar_weeks(year, month, records):
    """Split at week/month boundaries; assign noncolliding horizontal lanes."""
    weeks = []
    for days in Calendar(firstweekday=0).monthdayscalendar(year, month):
        valid = [d for d in days if d]
        first = date(year, month, valid[0])
        last = date(year, month, valid[-1])
        segments = []
        for row in records:
            start = max(first, date.fromisoformat(row["inicio"]))
            end = min(last, date.fromisoformat(row["termino"]))
            if start <= end:
                segments.append((start, end, row))
        segments.sort(key=lambda s: (s[0], s[1], s[2]["id"]))
        lane_ends = []
        bars = []
        for start, end, row in segments:
            lane = next((i for i, previous in enumerate(lane_ends) if previous < start), len(lane_ends))
            if lane == len(lane_ends):
                lane_ends.append(end)
            else:
                lane_ends[lane] = end
            bars.append({"first": start.weekday(), "last": end.weekday(), "lane": lane, "record": row,
                         "before": row["inicio"] < start.isoformat(),
                         "after": row["termino"] > end.isoformat()})
        weeks.append({"days": days, "bars": bars, "lanes": len(lane_ends)})
    return weeks
