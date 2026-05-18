from django.urls import path
from django.contrib.auth import views as auth_views
from .views import (
    #user_home,
     chat,
    #chat_ui,
    update_bot_access,
    get_bot_access,
    login_view,
    logout_view,
    home,
    create_bot_api,
    bot_page,
    get_session_messages,
    delete_session,
    delete_bot,
    create_user,
    delete_user,
    toggle_access,
    toggle_role,
    download_user_manual,
    manage_dashboard,
    manage_bot,
    manage_users,
    manage_bots,
    landing,
    test_connection
)

urlpatterns = [
   
     # LANDING PAGE
    path('', landing, name='landing'),

    # LOGIN
    path('login/', login_view, name='login'),

    #  Home
    path("home/", home, name="home"),
    #path("user/", user_home, name="user_home"),

    #  UI
    #path("chat-ui/", chat_ui),
    path("chat/", chat),
    path("bot/<int:bot_id>/", bot_page),

    #  Bot creation (with connection validation)
    path("api/create-bot/", create_bot_api),

    #  Download User manual
    path(
        "download-user-manual/",
        download_user_manual,
        name="download_user_manual"
    ),

    #  NEW: Session APIs
    path("api/session/<int:session_id>/", get_session_messages),
    path("api/session/<int:session_id>/delete/", delete_session),
    path("api/bot/<int:bot_id>/delete/", delete_bot),
    path("api/test-connection/", test_connection),
    path("logout/", logout_view, name="logout"),
    path("manage/", manage_dashboard, name="manage_dashboard"),
    path("api/bot/<int:bot_id>/toggle-access/<int:user_id>/", toggle_access),
    path("api/user/<int:user_id>/toggle-role/", toggle_role),
    path("api/user/create/", create_user),
    path("api/user/<int:user_id>/delete/", delete_user),
    path("bot/<int:bot_id>/manage/", manage_bot, name="manage_bot"),
    path("manage/users/", manage_users, name="manage_users"),
    path("manage/bots/", manage_bots, name="manage_bots"),
    path("api/bot/<int:bot_id>/access/", get_bot_access),
    path("api/bot/<int:bot_id>/access/update/", update_bot_access),
    
]