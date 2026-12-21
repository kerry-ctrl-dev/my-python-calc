import logging
import threading
import tkinter as tk
from dataclasses import replace

import customtkinter as ctk
from keyring.errors import KeyringError
from tkinter import messagebox

from ai_math import (
    AIProviderError,
    ask_math_question,
    get_api_key,
    remove_api_key,
    store_api_key,
    validate_custom_base_url,
)
from app_settings import AI_PROVIDERS, DEFAULT_MODELS, save_app_settings
from google_signin import GoogleSignInError, sign_in_with_google


class AssistantWindow(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.app = master
        self.settings_window = None
        self.request_running = False
        self.sign_in_running = False

        self.title("AI Math Assistant")
        self.geometry("620x700")
        self.minsize(520, 600)
        self.configure(fg_color="#1B1D24" if master.theme_mode == "dark" else "#E9EDF5")

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=18, pady=(16, 8))
        ctk.CTkLabel(
            header,
            text="AI Math Assistant",
            font=("Segoe UI Semibold", 20),
        ).pack(side="left")
        ctk.CTkButton(
            header,
            text="AI Settings",
            width=100,
            command=self.open_settings,
        ).pack(side="right")

        account_frame = ctk.CTkFrame(self, corner_radius=14)
        account_frame.pack(fill="x", padx=18, pady=(0, 12))
        self.account_status = ctk.CTkLabel(
            account_frame,
            text="",
            anchor="w",
        )
        self.account_status.pack(side="left", fill="x", expand=True, padx=12, pady=10)
        self.sign_in_button = ctk.CTkButton(
            account_frame,
            text="Sign in with Google",
            width=150,
            command=self.sign_in,
        )
        self.sign_in_button.pack(side="right", padx=(0, 8), pady=8)
        self.sign_out_button = ctk.CTkButton(
            account_frame,
            text="Sign out",
            width=76,
            command=self.sign_out,
        )
        self._refresh_account_status()

        ctk.CTkLabel(
            self,
            text="Ask a math question",
            font=("Segoe UI Semibold", 14),
            anchor="w",
        ).pack(fill="x", padx=20, pady=(2, 6))
        self.question_box = ctk.CTkTextbox(self, height=110, wrap="word")
        self.question_box.pack(fill="x", padx=18, pady=(0, 10))

        self.ask_button = ctk.CTkButton(
            self,
            text="Solve with AI",
            height=38,
            command=self.ask_question,
        )
        self.ask_button.pack(anchor="e", padx=18, pady=(0, 8))
        self.request_status = ctk.CTkLabel(self, text="", anchor="w")
        self.request_status.pack(fill="x", padx=20, pady=(0, 4))

        self.answer_box = ctk.CTkTextbox(self, wrap="word")
        self.answer_box.pack(fill="both", expand=True, padx=18, pady=(0, 8))
        self.answer_box.insert(
            "1.0",
            "AI-generated solutions can be incorrect. Check important results independently.",
        )
        self.answer_box.configure(state="disabled")
        ctk.CTkLabel(
            self,
            text="Questions are sent to the selected AI provider using your API key.",
            text_color="#9299A8",
            anchor="w",
        ).pack(fill="x", padx=20, pady=(0, 14))
        self._refresh_account_status()

    def _refresh_account_status(self):
        profile = self.app.app_settings.google_profile
        if profile:
            self.account_status.configure(text=f"Signed in locally as {profile['email']}")
            self.sign_in_button.pack_forget()
            self.sign_out_button.pack(side="right", padx=(0, 8), pady=8)
        else:
            self.account_status.configure(text="Not signed in · account data stays on this computer")
            self.sign_out_button.pack_forget()
            self.sign_in_button.pack(side="right", padx=(0, 8), pady=8)

    def open_settings(self):
        if self.settings_window is not None and self.settings_window.winfo_exists():
            self.settings_window.focus()
            return

        window = ctk.CTkToplevel(self)
        self.settings_window = window
        window.title("AI and Google Settings")
        window.geometry("520x570")
        window.minsize(460, 520)
        window.transient(self)

        frame = ctk.CTkScrollableFrame(window, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(
            frame,
            text="AI provider",
            font=("Segoe UI Semibold", 14),
            anchor="w",
        ).pack(fill="x", pady=(2, 4))
        provider_menu = ctk.CTkOptionMenu(
            frame,
            values=list(AI_PROVIDERS),
        )
        provider_menu.set(self.app.app_settings.ai_provider)
        provider_menu.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(frame, text="Model name", anchor="w").pack(fill="x", pady=(0, 4))
        model_entry = ctk.CTkEntry(frame)
        model_entry.insert(0, self.app.app_settings.ai_model)
        model_entry.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            frame,
            text="API key (saved in the operating system credential store)",
            anchor="w",
        ).pack(fill="x", pady=(0, 4))
        key_entry = ctk.CTkEntry(frame, show="*")
        key_entry.pack(fill="x")
        key_status = ctk.CTkLabel(frame, text="", anchor="w", text_color="#9299A8")
        key_status.pack(fill="x", pady=(4, 3))

        def refresh_key_status(*_args):
            try:
                configured = get_api_key(provider_menu.get()) is not None
            except KeyringError:
                key_status.configure(text="The OS credential store is unavailable.")
                return
            key_status.configure(
                text="A key is saved for this provider."
                if configured
                else "No key is saved for this provider."
            )

        previous_provider = [self.app.app_settings.ai_provider]

        def provider_changed(provider):
            if model_entry.get().strip() == DEFAULT_MODELS[previous_provider[0]]:
                model_entry.delete(0, "end")
                model_entry.insert(0, DEFAULT_MODELS[provider])
            previous_provider[0] = provider
            refresh_key_status()

        provider_menu.configure(command=provider_changed)
        refresh_key_status()

        ctk.CTkLabel(
            frame,
            text="API base URL (OpenAI-compatible provider only)",
            anchor="w",
        ).pack(fill="x", pady=(12, 4))
        base_url_entry = ctk.CTkEntry(frame)
        base_url_entry.insert(0, self.app.app_settings.custom_api_base_url)
        base_url_entry.pack(fill="x", pady=(0, 8))

        def forget_key():
            try:
                remove_api_key(provider_menu.get())
            except KeyringError as error:
                messagebox.showerror(
                    "Credential store unavailable",
                    f"The API key could not be removed: {error}",
                    parent=window,
                )
                return
            key_entry.delete(0, "end")
            refresh_key_status()

        ctk.CTkButton(
            frame,
            text="Remove saved key",
            fg_color="#7A3030",
            hover_color="#923A3A",
            command=forget_key,
        ).pack(anchor="e", pady=(0, 14))

        ctk.CTkLabel(
            frame,
            text="Google OAuth Desktop client ID",
            anchor="w",
        ).pack(fill="x", pady=(0, 4))
        client_id_entry = ctk.CTkEntry(frame)
        client_id_entry.insert(0, self.app.app_settings.google_client_id)
        client_id_entry.pack(fill="x", pady=(0, 4))
        ctk.CTkLabel(
            frame,
            text="The client ID is public configuration, not a secret. Create a Desktop OAuth client in Google Cloud.",
            text_color="#9299A8",
            wraplength=460,
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(0, 14))

        def save_settings():
            provider = provider_menu.get()
            model = model_entry.get().strip()
            base_url = base_url_entry.get().strip()
            client_id = client_id_entry.get().strip()
            api_key = key_entry.get()
            try:
                if not model or len(model) > 200:
                    raise ValueError("Enter a model name no longer than 200 characters.")
                if provider == "OpenAI-compatible":
                    base_url = validate_custom_base_url(base_url)
                updated = replace(
                    self.app.app_settings,
                    ai_provider=provider,
                    ai_model=model,
                    custom_api_base_url=base_url,
                    google_client_id=client_id,
                )
                save_app_settings(updated, self.app.app_settings_path)
            except (OSError, ValueError) as error:
                messagebox.showerror("Settings not saved", str(error), parent=window)
                return

            self.app.app_settings = updated
            if api_key.strip():
                try:
                    store_api_key(provider, api_key)
                except (KeyringError, ValueError) as error:
                    messagebox.showerror(
                        "API key not saved",
                        f"Settings were saved, but the API key could not be stored securely: {error}",
                        parent=window,
                    )
                    return

            key_entry.delete(0, "end")
            refresh_key_status()
            self.request_status.configure(text=f"Settings saved for {provider}.")
            window.destroy()
            self.settings_window = None

        ctk.CTkButton(
            frame,
            text="Save settings",
            command=save_settings,
        ).pack(fill="x", pady=(4, 0))

    def sign_in(self):
        if self.sign_in_running:
            return
        client_id = self.app.app_settings.google_client_id
        if not client_id:
            messagebox.showinfo(
                "Google sign-in setup",
                "Add your Google OAuth Desktop client ID in AI Settings first.",
                parent=self,
            )
            self.open_settings()
            return

        self.sign_in_running = True
        self.sign_in_button.configure(state="disabled")
        self.account_status.configure(text="Waiting for Google sign-in in your browser…")

        def worker():
            try:
                profile = sign_in_with_google(client_id)
                error = None
            except (GoogleSignInError, ValueError) as exception:
                profile = None
                error = str(exception)
            try:
                self.after(0, self._finish_sign_in, profile, error)
            except tk.TclError:
                return

        threading.Thread(target=worker, daemon=True).start()

    def _finish_sign_in(self, profile, error):
        if not self.winfo_exists():
            return
        self.sign_in_running = False
        self.sign_in_button.configure(state="normal")
        if error:
            self.account_status.configure(text="Google sign-in did not complete.")
            messagebox.showerror("Google sign-in failed", error, parent=self)
            return
        updated = replace(self.app.app_settings, google_profile=profile)
        try:
            save_app_settings(updated, self.app.app_settings_path)
        except OSError as save_error:
            logging.exception("Could not save the local Google profile.")
            messagebox.showerror(
                "Account not saved",
                f"Google sign-in succeeded, but the local profile could not be saved: {save_error}",
                parent=self,
            )
            return
        self.app.app_settings = updated
        self._refresh_account_status()

    def sign_out(self):
        if self.app.app_settings.google_profile is None:
            return
        updated = replace(self.app.app_settings, google_profile=None)
        try:
            save_app_settings(updated, self.app.app_settings_path)
        except OSError as error:
            messagebox.showerror(
                "Sign-out failed",
                f"The local account profile could not be cleared: {error}",
                parent=self,
            )
            return
        self.app.app_settings = updated
        self._refresh_account_status()

    def ask_question(self):
        if self.request_running:
            return
        question = self.question_box.get("1.0", "end-1c").strip()
        if not question:
            messagebox.showinfo("Enter a question", "Type a math question first.", parent=self)
            return

        settings = self.app.app_settings
        try:
            api_key = get_api_key(settings.ai_provider)
        except KeyringError as error:
            messagebox.showerror(
                "Credential store unavailable",
                f"The saved API key could not be read: {error}",
                parent=self,
            )
            return
        if api_key is None:
            messagebox.showinfo(
                "API key required",
                "Save an API key in AI Settings before asking a question.",
                parent=self,
            )
            self.open_settings()
            return

        self.request_running = True
        self.ask_button.configure(state="disabled")
        self.request_status.configure(text=f"Asking {settings.ai_provider}…")
        self._set_answer("Working on your question…")

        def worker():
            try:
                answer = ask_math_question(
                    question,
                    settings.ai_provider,
                    settings.ai_model,
                    api_key,
                    settings.custom_api_base_url,
                )
                error = None
            except (AIProviderError, ValueError) as exception:
                answer = None
                error = str(exception)
            try:
                self.after(0, self._finish_question, answer, error)
            except tk.TclError:
                return

        threading.Thread(target=worker, daemon=True).start()

    def _finish_question(self, answer, error):
        if not self.winfo_exists():
            return
        self.request_running = False
        self.ask_button.configure(state="normal")
        if error:
            self.request_status.configure(text="The request did not complete.")
            self._set_answer(error)
        else:
            self.request_status.configure(text="Answer received.")
            self._set_answer(answer)

    def _set_answer(self, text):
        self.answer_box.configure(state="normal")
        self.answer_box.delete("1.0", "end")
        self.answer_box.insert("1.0", text)
        self.answer_box.configure(state="disabled")
