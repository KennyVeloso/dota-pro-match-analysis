"""Update marked sections of the static dashboard while preserving the rest of the page."""
import re


def fill_blocks(page, namespace, blocks):
    for key, lines in blocks.items():
        marker = f"{namespace}:{key}"
        label = re.escape(marker)
        pattern = rf"(?ms)^([ ]*)<!-- {label} -->\n.*?^\1<!-- /{label} -->"

        def replace(match):
            indent = match[1]
            return ("\n" + indent).join([indent + f"<!-- {marker} -->", *lines, f"<!-- /{marker} -->"])

        page, count = re.subn(pattern, replace, page)
        if count != 1:
            raise ValueError(f"Expected one {marker} section")
    return page
