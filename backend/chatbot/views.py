from django.shortcuts import render, redirect, get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse, HttpResponse
from django.core.serializers.json import DjangoJSONEncoder
from django.contrib.auth.decorators import login_required
from django.contrib.auth import authenticate, login as auth_login
from django.views.decorators.cache import never_cache
from .db_connection import execute_query, get_connection_dynamic
from .llm_service import run_ai_query
from .models import Chatbot, ChatSession, ChatMessage, BotAccess


def landing(request):
    return render(request, "chatbot/landing.html")

# ------------------- LOGIN PAGE (ROOT) -------------------
@never_cache
def login_view(request):
    if request.user.is_authenticated:
      return redirect("home")   # or your main page
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(request, username=username, password=password)

        if user:
            auth_login(request, user)
            response = redirect("home")
            return response
        else:
            return render(request, "chatbot/login.html", {"error": "Invalid credentials"})

    return render(request, "chatbot/login.html")


from django.contrib.auth import logout

def logout_view(request):
    logout(request)
    return redirect("login")


# ------------------- USER HOME -------------------
# ------------------- HOME (ENTRY POINT) -------------------
@login_required
def home(request):
    if request.user.is_superuser:
        return redirect("admin_home")   # ✅ go to admin dashboard
    else:
        return redirect("user_home")    # ✅ go to user dashboard


# ------------------- ADMIN HOME -------------------
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import render
from .models import Chatbot


@login_required
def home(request):

    if request.user.is_superuser:
        # ✅ ADMIN → full access + user count per bot
        bots = Chatbot.objects.all().annotate(
            user_count=Count('botaccess')
        ).order_by("-created_at")

        return render(request, "chatbot/home.html", {
            "bots": bots
        })

    else:
        # ✅ USER → only assigned bots
        bots = Chatbot.objects.filter(
            botaccess__user=request.user
        ).distinct()

        return render(request, "chatbot/user_home.html", {
            "bots": bots
        })


@login_required
def manage_dashboard(request):
    if not request.user.is_superuser:
        return HttpResponse("Unauthorized", status=403)

    from django.contrib.auth.models import User

    users = User.objects.all()
    bots = Chatbot.objects.all()  # ✅ admins see all

    return render(request, "chatbot/manage.html", {
        "users": users,
        "bots": bots
    })


@login_required
def toggle_access(request, bot_id, user_id):
    bot = get_object_or_404(Chatbot, id=bot_id)
    user = get_object_or_404(User, id=user_id)

    obj = BotAccess.objects.filter(bot=bot, user=user)

    if obj.exists():
        obj.delete()
    else:
        BotAccess.objects.create(bot=bot, user=user)

    return JsonResponse({"status": "ok"})


@login_required
def toggle_role(request, user_id):
    if request.user.id == user_id:
        return JsonResponse({
            "error": "You cannot change your own role."
        }, status=400)
    user = get_object_or_404(User, id=user_id)

    role = request.POST.get("role")

    if role == "admin":
        user.is_superuser = True
        user.is_staff = True
    else:
        user.is_superuser = False
        user.is_staff = False

    user.save()

    return JsonResponse({"status": "ok"})

@csrf_exempt
@login_required
def create_user(request):
    username = request.POST.get("username")
    password = request.POST.get("password")

    user = User.objects.create_user(username=username, password=password)

    return JsonResponse({"status": "ok"})


@csrf_exempt
@login_required
def delete_user(request, user_id):
    if request.user.id == user_id:
        return JsonResponse({
            "error": "You cannot delete your own account."
        }, status=400)

    User.objects.filter(id=user_id).delete()
    return JsonResponse({"status": "ok"})


# ------------------- CHAT API -------------------
import traceback
from django.http import JsonResponse
@api_view(['POST'])
@login_required
def chat(request):
    question = request.data.get("question")
    bot_id = request.data.get("bot_id")
    session_id = request.data.get("session_id")

    if not question:
        return JsonResponse({
            "answer": "Please enter a question.",
            "sql": "",
            "results": [],
            "session_id": None
        })

    try:
        result = run_ai_query(question, bot_id, session_id, user=request.user)

        return JsonResponse({
            "answer": result.get("answer", ""),
            "sql": result.get("sql", ""),
            "results": result.get("results", []),
            "session_id": result.get("session_id")
        }, encoder=DjangoJSONEncoder, safe=False)

    except Exception as e:
        print(" CHAT ERROR:", str(e))
        traceback.print_exc()

        error_text = str(e).lower()

        if "connection" in error_text:
            msg = "Database connection issue. Please try again."

        elif "timeout" in error_text:
            msg = "The request took too long. Try again."

        elif "permission" in error_text or "unauthorized" in error_text:
            msg = "You do not have permission to perform this action."

        else:
            msg = "Unexpected server error. Please try again."

        return JsonResponse({
            "session_id": None,
            "question": "",
            "sql": "",
            "results": [],
            "answer": f"⚠️ {msg}"
        }, status=200)


# ------------------- LOAD SESSION -------------------
@api_view(['GET'])
@login_required
def get_session_messages(request, session_id):
    try:
        session = ChatSession.objects.get(id=session_id, user=request.user)

        # 🔒 SECURITY CHECK (THIS is what you asked about)
        if not request.user.is_superuser:
            has_access = BotAccess.objects.filter(
                user=request.user,
                bot=session.chatbot
            ).exists()

            if not has_access:
                return Response([])

        messages = ChatMessage.objects.filter(
            session=session
        ).order_by("created_at")

        data = [
            {
                "role": m.role,
                "content": m.content,
                "sql": m.sql_query,
                "results": m.results
            }
            for m in messages
        ]

        return Response(data)

    except Exception as e:
        print("SESSION LOAD ERROR:", e)
        return Response([])


# ------------------- DELETE SESSION -------------------
@login_required
@csrf_exempt
def delete_session(request, session_id):
    if request.method == "POST":
        try:
            ChatSession.objects.filter(id=session_id).delete()
            return JsonResponse({"status": "success"})
        except:
            return JsonResponse({"status": "error"})

    return JsonResponse({"status": "error"})


# ------------------- BOT PAGE (ACCESS CONTROL 🔥) -------------------
@login_required
def bot_page(request, bot_id):

    bot = get_object_or_404(Chatbot, id=bot_id)

    # 🔒 ACCESS CONTROL
    if not request.user.is_superuser:
        has_access = BotAccess.objects.filter(user=request.user, bot=bot).exists()
        if not has_access:
            return HttpResponse("Unauthorized", status=403)

    sessions = ChatSession.objects.filter(
        chatbot=bot,
        user=request.user
    ).order_by("-created_at")

    return render(request, "chatbot/bot.html", {
        "bot": bot,
        "sessions": sessions
    })


# ------------------- CREATE BOT (ADMIN ONLY) -------------------
@csrf_exempt
@login_required
def create_bot_api(request):

    if not request.user.is_superuser:
        return JsonResponse({"status": "error", "message": "Unauthorized"})

    if request.method == "POST":

        name = request.POST.get("name")
        server = request.POST.get("server")
        database = request.POST.get("database")
        username = request.POST.get("username")
        password = request.POST.get("password")

        if not name or not server or not database:
            return JsonResponse({
                "status": "error",
                "message": "Missing required fields"
            })

        try:
            temp_bot = Chatbot(
                name=name,
                server=server,
                database_name=database,
                username=username,
                password=password
            )

            conn = get_connection_dynamic(temp_bot)
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.close()
            conn.close()

        except Exception as e:
            return JsonResponse({
                "status": "error",
                "message": f"Database connection failed: {str(e)}"
            })

        # ✅ CREATE BOT WITH OWNER
        bot = Chatbot.objects.create(
            name=name,
            server=server,
            database_name=database,
            username=username,
            password=password,
            owner=request.user
        )

        # ✅ AUTO ACCESS FOR ADMIN
        BotAccess.objects.create(user=request.user, bot=bot)

        return JsonResponse({
            "status": "success",
            "bot_id": bot.id
        })

    return JsonResponse({"status": "error"})


# ------------------- DELETE BOT (ADMIN ONLY) -------------------
@login_required
def delete_bot(request, bot_id):

    if not request.user.is_superuser:
        return JsonResponse({"status": "error", "message": "Unauthorized"})

    if request.method == "POST":
        try:
            Chatbot.objects.filter(id=bot_id).delete()
            return JsonResponse({"status": "success"})
        except Exception as e:
            return JsonResponse({
                "status": "error",
                "message": str(e)
            })

    return JsonResponse({"status": "error"})


# ------------------- TEST CONNECTION -------------------
@csrf_exempt
@login_required
def test_connection(request):
    if request.method == "POST":
        try:
            server = request.POST.get("server")
            database = request.POST.get("database")
            username = request.POST.get("username")
            password = request.POST.get("password")

            if not server or not database:
                return JsonResponse({
                    "status": "error",
                    "message": "Missing server or database"
                })

            temp_bot = Chatbot(
                name="temp",
                server=server,
                database_name=database,
                username=username,
                password=password
            )

            conn = get_connection_dynamic(temp_bot)
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.close()
            conn.close()

            return JsonResponse({"status": "success"})

        except Exception as e:
            return JsonResponse({
                "status": "error",
                "message": str(e)
            })

    return JsonResponse({"status": "error"})

from django.contrib.auth.models import User


# ------------------- GET ACCESS -------------------
@login_required
def get_bot_access(request, bot_id):
    if not request.user.is_superuser:
        return JsonResponse({"status": "error"})

    bot = get_object_or_404(Chatbot, id=bot_id)

    users = User.objects.filter(is_superuser=False)

    data = []

    for user in users:
        has_access = BotAccess.objects.filter(user=user, bot=bot).exists()

        data.append({
            "id": user.id,
            "username": user.username,
            "has_access": has_access
        })

    return JsonResponse(data, safe=False)


# ------------------- UPDATE ACCESS -------------------
@csrf_exempt
@login_required
def update_bot_access(request, bot_id):
    if not request.user.is_superuser:
        return JsonResponse({"status": "error"})

    bot = get_object_or_404(Chatbot, id=bot_id)

    user_ids = request.POST.getlist("users")

    # clear old
    BotAccess.objects.filter(bot=bot).delete()

    # add new
    for uid in user_ids:
        user = User.objects.get(id=uid)
        BotAccess.objects.create(user=user, bot=bot)

    return JsonResponse({"status": "success"})

from django.contrib.auth.models import User

@login_required
def manage_bot(request, bot_id):
    if not request.user.is_superuser:
        return HttpResponse("Unauthorized", status=403)

    bot = get_object_or_404(Chatbot, id=bot_id)

    users = User.objects.all()

    access_users = BotAccess.objects.filter(bot=bot).values_list("user_id", flat=True)

    return render(request, "chatbot/manage_bot.html", {
        "bot": bot,
        "users": users,
        "access_users": access_users
    })


@login_required
def manage_users(request):
    if not request.user.is_superuser:
        return HttpResponse("Unauthorized", status=403)

    from django.contrib.auth.models import User
    users = User.objects.all()
    bots = Chatbot.objects.all()  # ✅ admins see all

    # 🔥 attach access info
    for bot in bots:
        bot.access_users = BotAccess.objects.filter(bot=bot).values_list("user_id", flat=True)

    return render(request, "chatbot/manage_users.html", {
        "users": users,
        "bots": bots
    })

@login_required
def manage_bots(request):
    if not request.user.is_superuser:
        return HttpResponse("Unauthorized", status=403)

    bots = Chatbot.objects.all()  # ✅ admins see all

    return render(request, "chatbot/manage_bots.html", {
        "bots": bots
    })


from django.http import FileResponse, Http404
from django.conf import settings
import os


def download_user_manual(request):

    file_path = os.path.join(
        settings.BASE_DIR,
        'static',
        'chatbot',
        'files',
        'user_manual.pdf'
    )

    if not os.path.exists(file_path):
        raise Http404("User manual not found.")

    return FileResponse(
        open(file_path, 'rb'),
        as_attachment=True,
        filename='User_Manual.pdf'
    )