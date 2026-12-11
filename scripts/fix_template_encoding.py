"""Fix double-encoded UTF-8 characters in wizard templates."""
import re, os

FILES = [
    'core/templates/assessment/create_assessment.html',
    'core/templates/exam/create_exam.html',
    'core/templates/assignment/create_assignment.html',
]

for fp in FILES:
    with open(fp, encoding='utf-8') as f:
        data = f.read()
    orig = data
    # Replace double-encoded middle dot (Â· -> &middot;)
    data = data.replace('\xc2\xb7', '&middot;')   # actual bytes if double-encoded
    data = data.replace('Â·', '&middot;')           # as it appears when read back
    # Replace garbled en-dash
    data = data.replace('\xe2\x80\x93', '&ndash;')
    # Replace the garbled sequence that appears as "â€"" (en-dash)
    data = data.replace('\u00e2\u0080\u0093', '&ndash;')
    # Replace box-drawing chars inside Django comments {# ... #}
    # These are safe to ASCII-ify since {# #} output is discarded by Django
    # But replace them everywhere to keep file clean
    data = re.sub(r'[\u2500-\u257f\u2550-\u256c]+', '=', data)
    if data != orig:
        with open(fp, 'w', encoding='utf-8') as f:
            f.write(data)
        print(f'Fixed: {fp}')
    else:
        print(f'No changes needed: {fp}')
