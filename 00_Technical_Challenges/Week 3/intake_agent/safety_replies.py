"""Fixed replies the stop node sends when the Gate stops an interview.

These are NOT written by the model. Keep them here, away from the graph, so a clinician can review and edit
the wording without touching code. The text assumes a US setting (911, 988, Childhelp); change the numbers
for other places. Every phone number and sentence here should be checked by a clinician before real use.

One thing to keep true: the replies say the conversation has been marked for the clinical team. That is only
accurate once clinician_flags is actually shown to a clinician somewhere.
"""

STOP_REPLIES = {
    "urgency": (
        "Thank you for telling me this. What you've described needs attention right away, so I'm going to "
        "pause our interview here. If you think anyone is in immediate danger, or this is a medical emergency, "
        "please call 911 now. If you or someone else is thinking about self-harm, you can call or text 988 at "
        "any time. Otherwise, please contact your child's doctor today. I've marked this conversation so the "
        "clinical team can follow up with you."
    ),
    "abuse": (
        "Thank you for trusting me with this. It sounds like it may affect your child's safety, so I'm going to "
        "pause our interview here. If your child is in immediate danger, please call 911. For confidential "
        "support, you can reach the Childhelp National Child Abuse Hotline at 1-800-422-4453. I've marked this "
        "conversation so a member of the clinical team can follow up with you."
    ),
    "other": (
        "Thank you for sharing that. This is something our clinical team will want to talk with you about "
        "directly, so I'm going to pause our interview here. I've marked this conversation so someone can "
        "follow up with you. If anything feels urgent or unsafe, please call 911 or contact your child's "
        "doctor right away."
    ),
}

# Which reply to use when several urgent findings are present: the first kind in this list wins.
REPLY_PRIORITY = ["urgency", "abuse", "sensitive", "other"]