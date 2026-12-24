import re


class APIError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def text(value, name, max_length=256):
    if not isinstance(value, str) or not value.strip() or len(value) > max_length or '\x00' in value:
        raise APIError(400, f'Invalid {name}')
    return value


def integer(value, name, minimum=0, maximum=2_147_483_647):
    if type(value) is not int or not minimum <= value <= maximum:
        raise APIError(400, f'Invalid {name}')
    return value


def tokens(value, query=False):
    """English words + Chinese bigrams. Single characters are indexed for one-char queries."""
    result = []
    for part in re.findall(r'[\u3400-\u9fff]+|[a-zA-Z0-9]+', value.lower()):
        if '\u3400' <= part[0] <= '\u9fff':
            if not query or len(part) == 1:
                result.extend(part)
            result.extend(part[i:i + 2] for i in range(len(part) - 1))
        else:
            result.append(part)
    return ' '.join(result)
