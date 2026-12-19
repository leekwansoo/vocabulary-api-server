def get_difficulty(difficulty_level):
    """Get the star representation of a difficulty level."""
    if difficulty_level == 1:
        return "⭐"
    if difficulty_level == 2:
        return "⭐⭐"
    if difficulty_level == 3:
        return "⭐⭐⭐"
    return "⭐"


def parse_expressions(text):
    """Parse comma- and newline-separated expressions."""
    return [
        expression.strip()
        for line in text.split('\n')
        for expression in line.split(',')
        if expression.strip()
    ]
