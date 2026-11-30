from datetime import date, datetime, timedelta, timezone

# Os hoteis seguem o horario de Fortaleza, que nao tem horario de verao:
# um deslocamento fixo de -3h dispensa a base tzdata (ausente no Windows).
FUSO_HOTEL = timezone(timedelta(hours=-3), "America/Fortaleza")


def agora() -> datetime:
    return datetime.now(FUSO_HOTEL)


def hoje() -> date:
    return agora().date()
