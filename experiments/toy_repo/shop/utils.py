def format_money(cents):
    return "${:d}.{:02d}".format(cents // 100, cents % 100)
