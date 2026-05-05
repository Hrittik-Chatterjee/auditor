def generate_email_draft(lead_name: str, audit_data: dict) -> str:
    """
    Rule-based engine that maps audit findings to value propositions
    and generates a personalized cold outreach email draft.
    """
    if not audit_data:
        return ""

    issues = []
    
    # Check SSL
    if audit_data.get('has_ssl') == 0:
        issues.append("your website is currently missing an SSL certificate, showing a 'Not Secure' warning to visitors")
        
    # Check SEO
    seo_issues = audit_data.get('seo_issues')
    if seo_issues:
        issues.append(f"there are some missing SEO tags ({seo_issues}) which hurts your ranking on Google")
        
    # Check Performance
    perf = audit_data.get('performance_score')
    if perf is not None and perf < 50:
        issues.append(f"the mobile site is loading quite slowly (scored {int(perf)}/100 on Google's speed test)")
        
    if not issues:
        return ""
        
    if len(issues) == 1:
        issues_text = issues[0]
    elif len(issues) == 2:
        issues_text = f"{issues[0]} and {issues[1]}"
    else:
        issues_text = f"{', '.join(issues[:-1])}, and {issues[-1]}"
        
    draft = f"""Subject: Quick question regarding your website

Hi team at {lead_name or 'there'},

I was looking at your website today and noticed that {issues_text}. 

These technical issues can often turn potential customers away before they even get a chance to see what you offer. I help local businesses fix exactly these kinds of technical roadblocks to increase their conversions.

Would you be open to a quick chat to see how we could easily resolve this?

Best regards,
[Your Name]
"""
    return draft

def get_pitchable_issues(audit_data: dict, has_website: bool) -> str:
    if not has_website:
        return "No Website"
        
    if not audit_data:
        return ""
        
    if audit_data.get('is_up') == 0:
        return "Website Offline or Broken"

    issues = []
    if audit_data.get('has_ssl') == 0:
        issues.append("Missing SSL (Not Secure)")
        
    seo_issues = audit_data.get('seo_issues')
    if seo_issues:
        issues.append("Poor SEO (Missing Tags)")
        
    perf = audit_data.get('performance_score')
    if perf is not None and perf < 50:
        issues.append("Slow Mobile Speed")
        
    return ", ".join(issues) if issues else "None (Good Shape)"
