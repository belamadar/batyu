import time

_T0 = time.perf_counter()

import flet as ft  # noqa: E402


def main(page: ft.Page):
    page.title = "Batyu"
    page.theme_mode = ft.ThemeMode.SYSTEM
    elapsed_ms = (time.perf_counter() - _T0) * 1000
    page.add(
        ft.SafeArea(
            content=ft.Column(
                [
                    ft.Text("Batyu", size=32, weight=ft.FontWeight.BOLD),
                    ft.Text("Hello from Flet on Android."),
                    ft.Text(f"Python start to first page: {elapsed_ms:.0f} ms"),
                ]
            )
        )
    )


ft.run(main)
