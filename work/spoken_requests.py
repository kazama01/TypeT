"""Validate model-selected spans without interpreting the user's language."""
import re

DECISIONS=('proceed','confirm','hold','deny','clarify')

def validate_reference(query,reference):
    """Bind exactly one occurrence to this query. The model supplies its meaning."""
    if not isinstance(reference,dict) or set(reference)!={'span','occurrence','possessive','topic'}:
        raise ValueError('Invalid reference')
    span,occurrence=reference['span'],reference['occurrence']
    if (not isinstance(span,str) or not span or span!=span.strip() or not span.isprintable()
            or type(occurrence) is not int or not 1<=occurrence<=len(query)
            or type(reference['possessive']) is not bool or not isinstance(reference['topic'],str)):
        raise ValueError('Invalid reference fields')
    # An occurrence of "it" inside "with" is not a separate token.
    # Delimit Latin words without requiring spaces in Japanese text.
    pattern=re.escape(span)
    if span[0].isascii() and span[0].isalnum():pattern=r'(?<![A-Za-z0-9_])'+pattern
    if span[-1].isascii() and span[-1].isalnum():pattern+=r'(?![A-Za-z0-9_])'
    for index,match in enumerate(re.finditer(pattern,query),1):
        if index==occurrence:return match.span()
    raise ValueError('Reference not in query')
