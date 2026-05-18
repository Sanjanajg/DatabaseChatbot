from django.db.models import Q
from .models import Chatbot

def user_bots(request):
    if request.user.is_authenticated:
        bots = Chatbot.objects.filter(
            Q(owner=request.user) | Q(botaccess__user=request.user)
        ).distinct()

        return {
            "user_bots": bots
        }

    return {}