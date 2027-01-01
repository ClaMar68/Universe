from textwrap import wrap


def fit_panel(text, aspect, *, top=.62, bottom=.10, maximum=.030, columns=72):
    lines = [part for line in text.splitlines() for part in (wrap(line, width=columns) or [""])]
    width = max((len(line) for line in lines), default=1)
    available_width = max(.15, aspect-.16)
    available_height = max(.15, 2.-top-bottom)
    scale = min(maximum, available_height/(1.22*max(1,len(lines))), available_width/(.72*max(1,width)))
    return "\n".join(lines), scale
