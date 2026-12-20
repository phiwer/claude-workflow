from textkit import shorten

def report_line(title):
    return "* " + shorten(title, 10)
