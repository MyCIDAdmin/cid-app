from django.urls import path

from . import alter_views, passkeys, views

app_name = "accounts"

urlpatterns = [
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path(
        "token/refresh/",
        views.DeviceAwareTokenRefreshView.as_view(),
        name="token-refresh",
    ),
    path("alter/", alter_views.AlterView.as_view(), name="alter"),
    path("alter/gesperrt/", alter_views.GesperrteView.as_view(), name="alter-gesperrt"),
    path(
        "alter/gesperrt/<uuid:pk>/",
        alter_views.GesperrteView.as_view(),
        name="alter-berichtigen",
    ),
    path("mensch/", views.MenschAufgabeView.as_view(), name="mensch"),
    path("register/", views.RegisterView.as_view(), name="register"),
    path("register/confirm/", views.RegisterConfirmView.as_view(), name="register-confirm"),
    path(
        "register/resend-code/",
        views.RegisterResendCodeView.as_view(),
        name="register-resend-code",
    ),
    path("password-reset/", views.PasswordResetRequestView.as_view(), name="password-reset"),
    path(
        "password-reset/confirm/",
        views.PasswordResetConfirmView.as_view(),
        name="password-reset-confirm",
    ),
    path(
        "pending-registrations/",
        views.PendingRegistrationsView.as_view(),
        name="pending-registrations",
    ),
    path(
        "pending-registrations/<uuid:pk>/approve/",
        views.ApproveRegistrationView.as_view(),
        name="pending-registration-approve",
    ),
    path(
        "pending-registrations/<uuid:pk>/refuse/",
        views.RefuseRegistrationView.as_view(),
        name="pending-registration-refuse",
    ),
    path("users/", views.UsersListView.as_view(), name="users-list"),
    path(
        "users/<uuid:pk>/changer_role/",
        views.ChangeUserRoleView.as_view(),
        name="user-change-role",
    ),
    path("me/", views.MeView.as_view(), name="me"),
    path("password-change/", views.PasswordChangeView.as_view(), name="password-change"),
    path("sessions/", views.SessionsView.as_view(), name="sessions"),
    path(
        "sessions/revoke-others/",
        views.SessionsRevokeOthersView.as_view(),
        name="sessions-revoke-others",
    ),
    path("sessions/<uuid:pk>/", views.SessionDetailView.as_view(), name="session-detail"),
    path("2fa/send-otp/", views.SendOTPView.as_view(), name="2fa-send-otp"),
    path("2fa/verify/", views.Verify2FAView.as_view(), name="2fa-verify"),
    path("2fa/totp/", views.TOTPSetupView.as_view(), name="2fa-totp"),
    path("passkeys/", passkeys.PasskeyListView.as_view(), name="passkeys"),
    path(
        "passkeys/register/options/",
        passkeys.PasskeyRegisterOptionsView.as_view(),
        name="passkey-register-options",
    ),
    path(
        "passkeys/register/verify/",
        passkeys.PasskeyRegisterVerifyView.as_view(),
        name="passkey-register-verify",
    ),
    path(
        "passkeys/login/options/",
        passkeys.PasskeyLoginOptionsView.as_view(),
        name="passkey-login-options",
    ),
    path(
        "passkeys/login/verify/",
        passkeys.PasskeyLoginVerifyView.as_view(),
        name="passkey-login-verify",
    ),
    path("passkeys/<uuid:pk>/", passkeys.PasskeyDetailView.as_view(), name="passkey-detail"),
    path("2fa/totp/confirm/", views.TOTPConfirmView.as_view(), name="2fa-totp-confirm"),
]
