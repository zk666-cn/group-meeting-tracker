"""Pure scheduling calculation; no database or web-page dependencies.

Availability: {user_id: None | {"YYYY-MM-DD": ["HH:MM", ...]}}.
None/missing key means not submitted. An empty dict is a submitted conflict.
Each range is {"date": "YYYY-MM-DD", "start": "HH:MM", "end": "HH:MM"}.
"""
from datetime import date


def _slot(value, allow_end=False):
    if not isinstance(value, str) or len(value) != 5 or value[2] != ':':
        raise ValueError('时间必须为 HH:MM 格式。')
    try:
        hour, minute = map(int, value.split(':'))
    except ValueError:
        raise ValueError('时间必须为 HH:MM 格式。') from None
    if allow_end and hour == 24 and minute == 0:
        return 48
    if hour < 0 or hour > 23 or minute not in (0, 30):
        raise ValueError('时间必须落在 30 分钟格边界。')
    return hour * 2 + minute // 30


def _clock(slot):
    return f'{slot // 2:02d}:{slot % 2 * 30:02d}'


def recommend(ranges, duration_minutes, invited, required, availability, unavailable=None):
    if isinstance(duration_minutes, bool) or not isinstance(duration_minutes, int) or duration_minutes <= 0 or duration_minutes % 30:
        raise ValueError('会议时长必须为正的 30 分钟整数倍。')
    members = list(invited)
    if not members or len(set(members)) != len(members):
        raise ValueError('受邀名单不能为空或重复。')
    must = set(required)
    if not must <= set(members):
        raise ValueError('必到人员必须属于受邀名单。')
    # Normalize ranges by day, merging overlaps and adjacent continuous blocks.
    days = {}
    for block in ranges:
        day = date.fromisoformat(block['date']).isoformat()
        start, end = _slot(block['start']), _slot(block['end'], allow_end=True)
        if start >= end:
            raise ValueError('每段范围应在同一天内，结束时间必须晚于开始时间。')
        days.setdefault(day, []).append((start, end))
    normalized = []
    for day in sorted(days):
        merged = []
        for start, end in sorted(days[day]):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
            else:
                merged.append((start, end))
        normalized.extend((day, start, end) for start, end in merged)
    free = {}
    for uid in members:
        answer = availability.get(uid)
        if answer is None:
            continue
        if not isinstance(answer, dict):
            raise ValueError('已填写答卷必须按日期提供空闲时间格。')
        free[uid] = {date.fromisoformat(day).isoformat(): {_slot(t) for t in times}
                     for day, times in answer.items()}
    blocked={uid:{date.fromisoformat(day).isoformat():{_slot(t) for t in times} for day,times in answer.items()} for uid,answer in (unavailable or {}).items() if uid in members}
    windows = []
    length = duration_minutes // 30
    for day, start, end in normalized:
        prefix = {}
        for uid in free:
            values = [0]
            day_free = free[uid].get(day, set())
            for slot in range(start, end):
                values.append(values[-1] + int(slot in day_free))
            prefix[uid] = values
        for offset in range(end - start - length + 1):
            states = {uid: ('conflict' if any(slot in blocked.get(uid,{}).get(day,set()) for slot in range(start+offset,start+offset+length)) else 'unfilled' if uid not in free else
                       ('available' if prefix[uid][offset + length] - prefix[uid][offset] == length else 'conflict'))
                      for uid in members}
            conflicts = [uid for uid in members if uid in must and states[uid] == 'conflict']
            unfilled = [uid for uid in members if uid in must and states[uid] == 'unfilled']
            windows.append(dict(date=day, start=_clock(start + offset), end=_clock(start + offset + length),
                                available_count=sum(s == 'available' for s in states.values()),
                                invited_count=len(members), required_conflicts=conflicts,
                                required_unfilled=unfilled, states=states))
    formal = [w for w in windows if not w['required_conflicts'] and not w['required_unfilled']]
    formal.sort(key=lambda w: (-w['available_count'], w['date'], w['start']))
    coordination = []
    if not formal:
        coordination = sorted(windows, key=lambda w: (len(w['required_conflicts']), -w['available_count'],
                                                      w['date'], w['start']))[:3]
    return dict(formal=formal, coordination=coordination,
                unfilled=[uid for uid in members if uid not in free])
