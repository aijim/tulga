from tulga.actions.action_schema import Action

def make_report(title, rows):
    return {'title': title, 'rows': list(rows)}

def reporting_action():
    return Action('make_report', make_report, ('title', 'rows'))
