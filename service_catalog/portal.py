"""Entry point of the Service Catalog portal: builds the grouped sidebar and runs the selected page.

Run it with `streamlit run service_catalog/portal.py`.
"""

from __future__ import annotations

import streamlit as st

from service_catalog.infrahub import VISITOR_AUTH, VISITOR_AUTH_FIELD
from service_catalog.navigation import SECTIONS

if VISITOR_AUTH:
    st.sidebar.text_input(
        "Infrahub visitor API token",
        type="password",
        key=VISITOR_AUTH_FIELD,
        help="Copy the guest API token from the public sandbox page.",
    )
    if not (st.session_state.get(VISITOR_AUTH_FIELD) or "").strip():
        st.info("Enter the sandbox's guest API token to open the Service Catalogue.")
        st.stop()

pages = {
    section: [
        st.Page(page.path, title=page.title, icon=page.icon, url_path=page.url_path, default=page.default)
        for page in section_pages
    ]
    for section, section_pages in SECTIONS.items()
}

st.navigation(pages).run()
