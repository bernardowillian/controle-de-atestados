from datetime import date, timedelta

def end_date(start: date, days: int) -> date:
    if type(days) is not int or days < 1:
        raise ValueError("Informe uma quantidade inteira e positiva de dias.")
    return start + timedelta(days=days - 1)

def count_days(start: date, end: date) -> int:
    if end < start:
        raise ValueError("A data final não pode ser anterior à inicial.")
    return (end - start).days + 1

def expected_return(end: date) -> date:
    return end + timedelta(days=1)
