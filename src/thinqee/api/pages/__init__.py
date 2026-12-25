# SPDX-License-Identifier: Apache-2.0
"""The instance's admin pages (Q23, ADR-022): one shared shell, the door, the console.

The deployed instance is the admin interface — end users only ever meet the persona through the
widget embedded on the owner's own site. Everything served from here is for the owner: the door on
`/` (setup / login), the console, and the studio share the shell's header and design tokens.
"""

from thinqee.api.pages.console import CONSOLE_PAGE_HTML
from thinqee.api.pages.door import login_page, setup_page
from thinqee.api.pages.shell import SHELL_CSS, page_headers, shell_header, shell_page

__all__ = ["CONSOLE_PAGE_HTML", "SHELL_CSS", "login_page", "page_headers", "setup_page", "shell_header",
           "shell_page"]
