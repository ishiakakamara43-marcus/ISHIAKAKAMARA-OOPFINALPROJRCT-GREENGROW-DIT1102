"""English / French translation layer for GreenGrow.

Design
------
* The whole code base keeps writing its text in English (so nothing that already works is touched).
* ``tr(text)`` returns the French version when French is the active language, otherwise the text unchanged.
* Exact phrases live in ``FR``; sentences that contain numbers / names (f-strings) are handled by ``_PATTERNS``.
* Data stored in the database (statuses, categories, roles...) always stays English; only what is *displayed*
  is translated, so switching language never corrupts or duplicates records.
* The Qt side (applying ``tr`` to every label, button, table, dialog...) lives in ``app/ui/i18n_qt.py``.
"""
from __future__ import annotations

import re
from functools import lru_cache

LANGUAGES = ("English", "Français")  # values shown in Settings -> Language
_FRENCH = False


def normalize_language(value: str | None) -> str:
    """Map any stored value ('French', 'fr', 'Francais'...) to one of LANGUAGES."""
    v = (value or "").strip().lower()
    return "Français" if v in ("français", "francais", "french", "fr", "fr-fr") else "English"


def set_language(value: str | None) -> None:
    global _FRENCH
    _FRENCH = normalize_language(value) == "Français"
    _translate.cache_clear()


def current_language() -> str:
    return "Français" if _FRENCH else "English"


def is_french() -> bool:
    return _FRENCH


def tr(text):
    """Translate *text* into the active language (identity for English / non-strings)."""
    if not _FRENCH or not isinstance(text, str) or not text.strip():
        return text
    return _translate(text)


# ---------------------------------------------------------------------------------------------
# Exact phrases
# ---------------------------------------------------------------------------------------------
FR: dict[str, str] = {
    # ---- navigation / page titles -------------------------------------------------------
    "Dashboard": "Tableau de bord", "Greenhouses": "Serres", "Greenhouse": "Serre",
    "Fields": "Champs", "Field": "Champ", "Crops & Varieties": "Cultures et variétés",
    "Crops": "Cultures", "Crop": "Culture", "Tasks": "Tâches", "Task": "Tâche",
    "Harvest": "Récolte", "Harvests": "Récoltes", "Climate Monitoring": "Suivi climatique",
    "Climate": "Climat", "Inventory": "Inventaire", "Inventory Management": "Gestion de l'inventaire",
    "Workers": "Ouvriers", "Worker": "Ouvrier", "Farmers": "Agriculteurs", "Farmer": "Agriculteur",
    "Finance": "Finances", "Finance Management": "Gestion financière",
    "Reports & Analytics": "Rapports et analyses", "Calendar": "Calendrier", "Farm Calendar": "Calendrier agricole",
    "Settings": "Paramètres", "Users": "Utilisateurs", "Expenses": "Dépenses", "Expense": "Dépense",
    "GreenGrow - All-in-One Farm Management System": "GreenGrow - Système de gestion agricole tout-en-un",
    "All-in-One Farm Management System": "Système de gestion agricole tout-en-un",
    "Main navigation": "Navigation principale", "Global search": "Recherche globale",
    # ---- search placeholders ------------------------------------------------------------
    "Search crops, greenhouses, tasks, inventory, reports...": "Rechercher cultures, serres, tâches, inventaire, rapports...",
    "Search greenhouses, codes, crops...": "Rechercher serres, codes, cultures...",
    "Search fields, soil types, status...": "Rechercher champs, types de sol, statuts...",
    "Search crops, varieties, locations...": "Rechercher cultures, variétés, emplacements...",
    "Search tasks, categories, workers...": "Rechercher tâches, catégories, ouvriers...",
    "Search harvests, crops, grades...": "Rechercher récoltes, cultures, qualités...",
    "Search climate readings, greenhouses...": "Rechercher relevés climatiques, serres...",
    "Search inventory items, categories...": "Rechercher articles, catégories...",
    "Search workers, roles, status...": "Rechercher ouvriers, rôles, statuts...",
    "Search farmers, farms, locations...": "Rechercher agriculteurs, exploitations, lieux...",
    "Search transactions, categories, descriptions...": "Rechercher transactions, catégories, descriptions...",
    "Search reports and analytics...": "Rechercher rapports et analyses...",
    "Search events, schedules, locations...": "Rechercher événements, plannings, lieux...",
    "Search settings and preferences...": "Rechercher paramètres et préférences...",
    "Search expenses...": "Rechercher des dépenses...", "Search items...": "Rechercher des articles...",
    # ---- top bar / menu / alerts ----------------------------------------------------------
    "Alerts": "Alertes", "Account & Settings": "Compte et paramètres", "Log Out": "Se déconnecter",
    "PostgreSQL Settings...": "Paramètres PostgreSQL...", "GreenGrow Alerts": "Alertes GreenGrow",
    "Everything looks great! No urgent alerts right now.": "Tout va bien ! Aucune alerte urgente pour le moment.",
    "Access restricted": "Accès restreint",
    # ---- generic buttons / words -------------------------------------------------------------
    "Edit": "Modifier", "Delete": "Supprimer", "Add": "Ajouter", "+ Add": "+ Ajouter", "Save": "Enregistrer",
    "Cancel": "Annuler", "Close": "Fermer", "OK": "OK", "Yes": "Oui", "No": "Non", "Apply": "Appliquer",
    "Export CSV": "Exporter en CSV", "Exported": "Exporté", "Export complete": "Exportation terminée",
    "View All →": "Tout voir →", "All": "Tous", "All Status": "Tous les statuts", "Error": "Erreur",
    "Success": "Succès", "Saved": "Enregistré", "Show": "Afficher", "Hide": "Masquer", "Open": "Ouvrir",
    "Discard": "Abandonner", "Help": "Aide", "Reset": "Réinitialiser", "Retry": "Réessayer", "Ignore": "Ignorer",
    "Save All": "Tout enregistrer", "Yes to All": "Oui pour tout", "No to All": "Non pour tout",
    "Select a record": "Sélectionnez un enregistrement", "Please select a row first.": "Veuillez d'abord sélectionner une ligne.",
    "Delete record": "Supprimer l'enregistrement", "This cannot be undone.": "Cette action est irréversible.",
    "Database error": "Erreur de base de données", "Please check the form": "Veuillez vérifier le formulaire",
    "Choose a folder for the CSV files": "Choisissez un dossier pour les fichiers CSV",
    "CSV files (*.csv)": "Fichiers CSV (*.csv)", "Text files (*.txt)": "Fichiers texte (*.txt)",
    "ZIP archives (*.zip)": "Archives ZIP (*.zip)",
    "Images (*.png *.jpg *.jpeg *.webp *.bmp)": "Images (*.png *.jpg *.jpeg *.webp *.bmp)",
    "* required": "* obligatoire", " (optional)": " (facultatif)", "- none -": "- aucun -", "Set date": "Définir la date",
    "Today": "Aujourd'hui", "Month": "Mois", "List": "Liste", "Total": "Total", "Current": "Actuel", "Target": "Objectif",
    "Monitor": "Suivi", "Check": "Contrôle", "Ideal": "Idéal", "Mixed": "Mixte", "Standard": "Standard",
    "Excellent": "Excellent", "Normal": "Normal", "Unknown": "Inconnu", "Other": "Autre", "Info": "Information",
    "Warning": "Avertissement", "Question": "Question", "Details": "Détails",
    # ---- statuses / enumerations (display only) --------------------------------------------
    "Active": "Actif", "Disabled": "Désactivé", "Inactive": "Inactif", "Healthy": "Sain", "Good": "Bon",
    "Needs attention": "À surveiller", "At risk": "À risque", "Pending": "En attente", "Scheduled": "Planifié",
    "Done": "Terminé", "Completed": "Terminé", "Overdue": "En retard", "Cancelled": "Annulé", "Upcoming": "À venir",
    "Growing": "En croissance", "Seedling": "Semis", "Flowering": "Floraison", "Fruiting": "Fructification",
    "Harvest-ready": "Prêt à récolter", "Harvested": "Récolté", "Preparing": "En préparation",
    "Fallow": "En jachère", "Maintenance": "Maintenance", "On leave": "En congé", "On Leave": "En congé",
    "In Stock": "En stock", "Low Stock": "Stock faible", "Out of Stock": "Rupture de stock",
    "Reserved": "Réservé", "Expired": "Expiré", "High": "Élevée", "Medium": "Moyenne", "Low": "Faible",
    "Admin": "Administrateur", "Farm Manager": "Responsable d'exploitation", "Viewer": "Lecteur",
    "Loam": "Limoneux", "Clay": "Argileux", "Sandy": "Sableux", "Silt": "Limoneux fin",
    "Irrigation": "Irrigation", "Fertilization": "Fertilisation", "Pest control": "Lutte antiparasitaire",
    "Inspection": "Inspection", "Cleaning": "Nettoyage", "Planting": "Plantation",
    "Seeds": "Semences", "Fertilizer": "Engrais", "Fertilizers": "Engrais", "Pesticides": "Pesticides",
    "Labour": "Main-d'œuvre", "Equipment": "Équipement", "Utilities": "Services publics", "Tools": "Outils",
    "Farm Supplies": "Fournitures agricoles", "Piece": "Pièce", "Farming Task": "Tâche agricole",
    "Training": "Formation", "Meeting": "Réunion", "Event Categories": "Catégories d'événements",
    # ---- model field labels ------------------------------------------------------------------
    "Code": "Code", "Name": "Nom", "Area (m2)": "Surface (m²)", "Variety": "Variété",
    "Location (e.g. GH-01)": "Emplacement (p. ex. GH-01)", "Planted on": "Planté le", "Expected harvest": "Récolte prévue",
    "Stage": "Stade", "Health": "Santé", "Expected yield (kg)": "Rendement prévu (kg)", "Progress": "Progression",
    "Days to harvest": "Jours avant récolte", "Category": "Catégorie", "Location": "Emplacement",
    "Due date": "Échéance", "Status": "Statut", "Assigned to": "Assigné à", "Harvest date": "Date de récolte",
    "Quantity (kg)": "Quantité (kg)", "Price per kg": "Prix au kg", "Grade": "Qualité", "Description": "Description",
    "Amount": "Montant", "Date": "Date", "Recorded at": "Enregistré le", "Temperature (C)": "Température (°C)",
    "Temperature (°C)": "Température (°C)", "Humidity (%)": "Humidité (%)", "CO2 (ppm)": "CO₂ (ppm)",
    "Light (lux)": "Lumière (lux)", "Soil moisture (%)": "Humidité du sol (%)", "Item name": "Nom de l'article",
    "Unit": "Unité", "Quantity": "Quantité", "Reorder level": "Seuil de réapprovisionnement", "Unit cost": "Coût unitaire",
    "Expiry date": "Date d'expiration", "Total value": "Valeur totale", "Event title": "Titre de l'événement",
    "Event date": "Date de l'événement", "Time": "Heure", "Priority": "Priorité", "Notes": "Notes",
    "Main crop": "Culture principale", "Soil type": "Type de sol", "Full name": "Nom complet", "Full Name": "Nom complet",
    "Email": "E-mail", "Phone": "Téléphone", "Farm name": "Nom de l'exploitation", "Job title": "Poste",
    "Daily wage": "Salaire journalier", "Role": "Rôle", "Password hash": "Empreinte du mot de passe",
    "Last login": "Dernière connexion", "Username": "Nom d'utilisateur", "Password": "Mot de passe",
    "Expected harvest cannot be before the planting date.": "La récolte prévue ne peut pas précéder la date de plantation.",
    "Humidity and soil moisture cannot exceed 100%.": "L'humidité et l'humidité du sol ne peuvent pas dépasser 100 %.",
    "pH cannot exceed 14.": "Le pH ne peut pas dépasser 14.", "Phone number looks invalid.": "Le numéro de téléphone semble invalide.",
    "Password must be at least 4 characters.": "Le mot de passe doit contenir au moins 4 caractères.",
    "Username must be 3-60 characters (letters, digits, ., _, -).": "Le nom d'utilisateur doit contenir 3 à 60 caractères (lettres, chiffres, ., _, -).",
    # ---- dashboard -----------------------------------------------------------------------------
    "Welcome back! Here is your farm at a glance": "Bon retour ! Voici un aperçu de votre exploitation",
    "Grow Smarter,\nFarm Better!": "Cultivez malin,\nExploitez mieux !", "Total Fields": "Total des champs",
    "Crops Growing": "Cultures en croissance", "Today's Tasks": "Tâches du jour", "Revenue": "Revenus", "Net Profit": "Bénéfice net",
    "Crop Health Overview": "État de santé des cultures", "Environmental Conditions": "Conditions environnementales",
    "● Live Data": "● Données en direct", "Quick Actions": "Actions rapides", "Upcoming Tasks": "Tâches à venir",
    "Farm Productivity": "Productivité de l'exploitation", "Recent Activities": "Activités récentes",
    "Add Crop": "Ajouter une culture", "New Task": "Nouvelle tâche",
    "No crops yet — use Quick Actions to add one.": "Aucune culture — utilisez les actions rapides pour en ajouter.",
    "Temperature": "Température", "Humidity": "Humidité", "Soil Moisture": "Humidité du sol", "pH Level": "Niveau de pH",
    "Light": "Lumière", "No climate readings yet — click 'Log Climate' to add one.": "Aucun relevé climatique — cliquez sur « Climat » pour en ajouter un.",
    "All tasks completed!": "Toutes les tâches sont terminées !",
    # ---- charts / empty states ----------------------------------------------------------------
    "No data available yet": "Aucune donnée disponible", "No harvest data yet": "Aucune donnée de récolte",
    "No analytics data yet": "Aucune donnée d'analyse", "No readings recorded yet": "Aucun relevé enregistré",
    "Yield (×100 kg)": "Rendement (×100 kg)", "Revenue (×$100)": "Revenus (×100 $)", "Area (k m²)": "Surface (k m²)",
    "Harvested (kg)": "Récolté (kg)", "Expected (kg)": "Prévu (kg)", "Temp (°C)": "Temp. (°C)",
    "Soil Moisture (%)": "Humidité du sol (%)", "Temp": "Temp.", "Moisture": "Humidité",
    # ---- entity pages ---------------------------------------------------------------------------
    "Manage and monitor your farm records": "Gérez et suivez les enregistrements de votre exploitation",
    "Monitor controlled-environment structures and crops": "Suivez les structures à environnement contrôlé et les cultures",
    "Smart Greenhouses,\nSteady Yields!": "Serres intelligentes,\nRendements stables !",
    "Monitor · Manage · Optimize your open farmland": "Suivre · Gérer · Optimiser vos terres cultivées",
    "Healthy Fields,\nBountiful Harvests!": "Champs sains,\nRécoltes abondantes !",
    "Manage Your Crops for a Bountiful Harvest": "Gérez vos cultures pour une récolte abondante",
    "Healthy Crops,\nHigher Yields!": "Cultures saines,\nMeilleurs rendements !",
    "Organize daily farm duties and track completion": "Organisez les tâches quotidiennes et suivez leur avancement",
    "Stay Organized,\nGrow Stronger!": "Restez organisé,\nGagnez en force !",
    "Track and Manage Your Harvest Records": "Suivez et gérez vos récoltes",
    "Harvest More,\nGrow Prosper!": "Récoltez plus,\nProspérez !",
    "Monitor and Manage Your Farm Environment": "Surveillez et gérez l'environnement de votre exploitation",
    "Optimal Climate,\nHigher Yields!": "Climat optimal,\nMeilleurs rendements !",
    "Manage farm staff, roles, wages, and attendance": "Gérez le personnel, les rôles, les salaires et la présence",
    "Our Team,\nOur Strength!": "Notre équipe,\nNotre force !",
    "Manage Your Farmers and Grow Together": "Gérez vos agriculteurs et grandissez ensemble",
    "Empowering\nOur Farmers!": "Donner du pouvoir\nà nos agriculteurs !",
    "Our Greenhouses": "Nos serres", "Protected structures": "Structures protégées", "In preparation": "En préparation",
    "Under service": "En entretien", "Active plantings": "Plantations actives", "Our Fields": "Nos champs",
    "Field Performance": "Performance des champs", "Soil Conditions": "Conditions du sol", "Crop Distribution": "Répartition des cultures",
    "Registered fields": "Champs enregistrés", "Crops growing": "Cultures en croissance", "Harvest average": "Moyenne des récoltes",
    "Crop Cards Overview": "Aperçu des fiches de cultures", "Expected vs Harvested Yield (kg)": "Rendement prévu vs récolté (kg)",
    "Active crops": "Cultures actives", "Distinct varieties": "Variétés distinctes", "Projected total": "Total prévu",
    "Healthy & Good": "Sains et bons", "Recorded harvests": "Récoltes enregistrées", "Growth cycle": "Cycle de croissance",
    "Mark Done": "Marquer comme terminé", "Tasks by Category": "Tâches par catégorie", "All farm tasks": "Toutes les tâches",
    "Awaiting action": "En attente d'action", "Planned ahead": "Planifiées", "Finished": "Terminées", "Past due date": "Échéance dépassée",
    "Overall progress": "Progression globale", "Crop Production (kg)": "Production par culture (kg)",
    "Harvest Revenue Trend": "Tendance des revenus de récolte", "Recorded entries": "Entrées enregistrées",
    "Distinct crops": "Cultures distinctes", "Top quality": "Qualité supérieure", "Gross harvest sales": "Ventes brutes de récolte",
    "Per harvest": "Par récolte", "Environmental Sensors": "Capteurs environnementaux", "Soil pH": "pH du sol",
    "Light Intensity": "Intensité lumineuse", "CO₂ Levels": "Niveaux de CO₂",
    "Climate Trends (Recent Readings)": "Tendances climatiques (relevés récents)", "Notify Worker": "Notifier l'ouvrier",
    "Demonstrates Worker(Person, Notifiable) multiple-inheritance mixin": "Illustre l'héritage multiple Worker(Person, Notifiable)",
    "Workers by Role": "Ouvriers par rôle", "Worker Performance Overview": "Aperçu de la performance des ouvriers",
    "Daily farm check-in": "Pointage quotidien", "Worker Notification": "Notification à l'ouvrier", "Team members": "Membres de l'équipe",
    "Currently away": "Actuellement absents", "Job roles": "Postes", "Per day": "Par jour", "Active workforce": "Effectif actif",
    "Farmers by Location": "Agriculteurs par lieu", "Farmer Network Metrics": "Indicateurs du réseau d'agriculteurs",
    "Member farmers": "Agriculteurs membres", "Active farms": "Exploitations actives", "Districts covered": "Districts couverts",
    "Email reachable": "Joignables par e-mail", "SMS/Call ready": "Joignables par SMS/appel", "Active network": "Réseau actif",
    "Total Greenhouses": "Total des serres", "Total Area": "Surface totale", "Crops Grown": "Cultures produites",
    "Active Fields": "Champs actifs", "Crops Planted": "Cultures plantées", "Avg Yield": "Rendement moyen", "Field Health": "Santé des champs",
    "Total Crops": "Total des cultures", "Varieties": "Variétés", "Expected Yield": "Rendement prévu", "Healthy Crops": "Cultures saines",
    "Avg Progress": "Progression moyenne", "Total Tasks": "Total des tâches", "Completion Rate": "Taux d'achèvement",
    "Total Harvests": "Total des récoltes", "Harvested Qty": "Quantité récoltée", "Crops Harvested": "Cultures récoltées",
    "Grade A Share": "Part de qualité A", "Avg Yield / Entry": "Rendement moyen / entrée", "Latest sensor": "Dernier capteur",
    "Relative humidity": "Humidité relative", "Root zone": "Zone racinaire", "PAR light": "Lumière PAR",
    "Total Workers": "Total des ouvriers", "Active Workers": "Ouvriers actifs", "Distinct Roles": "Rôles distincts",
    "Avg Daily Wage": "Salaire journalier moyen", "Attendance": "Présence", "Task Completion": "Tâches terminées",
    "Productivity": "Productivité", "Teamwork": "Travail d'équipe", "Total Farmers": "Total des agriculteurs",
    "Registered Farms": "Exploitations enregistrées", "Locations": "Lieux", "With Email": "Avec e-mail", "With Phone": "Avec téléphone",
    "Network Health": "Santé du réseau", "Contact Coverage": "Couverture des contacts", "Satisfaction": "Satisfaction",
    "No greenhouses match your filter.": "Aucune serre ne correspond à votre filtre.", "No fields found.": "Aucun champ trouvé.",
    "No crops match the current filter.": "Aucune culture ne correspond au filtre actuel.", "No readings": "Aucun relevé",
    "Target Yield": "Rendement cible", "Edit Crop": "Modifier la culture",
    # ---- finance / reports ----------------------------------------------------------------------
    "Track Your Finances, Expenses, and Farm Profitability": "Suivez vos finances, vos dépenses et la rentabilité de l'exploitation",
    "Increase Profit,\nBuild Wealth!": "Augmentez les profits,\nCréez de la richesse !",
    "Total Income": "Revenus totaux", "Avg Expense": "Dépense moyenne", "Transactions": "Transactions", "Profit Margin": "Marge bénéficiaire",
    "Total Revenue": "Chiffre d'affaires total", "Total Expenses": "Total des dépenses", "Expense Breakdown": "Répartition des dépenses",
    "Expense Transactions": "Transactions de dépenses", "+ Add Expense": "+ Ajouter une dépense",
    "Financial Overview (Income · Expenses · Profit)": "Aperçu financier (revenus · dépenses · bénéfice)",
    "Income vs Expenses": "Revenus vs dépenses", "Financial Summary": "Résumé financier", "Net earnings": "Gains nets",
    "Per expense": "Par dépense", "Total records": "Total des enregistrements", "Income": "Revenus", "Profit": "Bénéfice",
    "Select an expense": "Sélectionnez une dépense", "Delete expense": "Supprimer la dépense",
    "Export Expenses CSV": "Exporter les dépenses en CSV",
    "Track Performance, Analyse Data and Make Better Decisions": "Suivez la performance, analysez les données et prenez de meilleures décisions",
    "Data Driven\nAgriculture!": "Une agriculture\nguidée par les données !", "Total Production": "Production totale", "Task Success": "Réussite des tâches",
    "Crop Performance (Yield kg vs Revenue)": "Performance des cultures (rendement kg vs revenus)", "Key Insights": "Points clés",
    "Production by Crop": "Production par culture", "Total kg": "Total kg", "Detailed Farm Report": "Rapport détaillé de l'exploitation",
    "Gross sales": "Ventes brutes", "Total costs": "Coûts totaux", "Net income": "Résultat net", "Return rate": "Taux de rendement",
    "Save Report (.txt)": "Enregistrer le rapport (.txt)", "Export All Data (CSV)": "Exporter toutes les données (CSV)",
    "Save report": "Enregistrer le rapport",
    "Your data belongs to you: export text reports or all farm tables as open CSV files at any time.":
        "Vos données vous appartiennent : exportez à tout moment des rapports texte ou toutes les tables au format CSV ouvert.",
    "Record harvests, expenses, and inventory to unlock automated insights.":
        "Enregistrez récoltes, dépenses et inventaire pour obtenir des analyses automatiques.",
    "GREENGROW FARM REPORT": "RAPPORT DE L'EXPLOITATION GREENGROW", "FINANCIAL SUMMARY": "RÉSUMÉ FINANCIER",
    "YIELD BY CROP (kg)": "RENDEMENT PAR CULTURE (kg)", "EXPENSES BY CATEGORY": "DÉPENSES PAR CATÉGORIE", "TASKS": "TÂCHES",
    "INVENTORY SUMMARY": "RÉSUMÉ DE L'INVENTAIRE", "No harvests recorded": "Aucune récolte enregistrée",
    "No expenses recorded": "Aucune dépense enregistrée", "No tasks recorded": "Aucune tâche enregistrée",
    # ---- calendar ----------------------------------------------------------------------------------
    "+ Add Event": "+ Ajouter un événement", "Mark Completed": "Marquer comme terminé", "Upcoming Events": "Événements à venir",
    "Calendar Legend": "Légende du calendrier", "Total Events": "Total des événements", "Today's Schedule": "Programme du jour",
    "Finished events": "Événements terminés", "Scheduled ahead": "Planifiés à venir", "Linked farm tasks": "Tâches agricoles liées",
    "Delete event": "Supprimer l'événement", "Export Calendar CSV": "Exporter le calendrier en CSV",
    "Manage Your Farm Schedule and Activities": "Gérez le planning et les activités de l'exploitation",
    "Plan Ahead,\nFarm Better!": "Planifiez,\nExploitez mieux !", "Farm Activities": "Activités agricoles", "On track": "Dans les temps",
    "Select an event": "Sélectionnez un événement", "Please select an event row first.": "Veuillez d'abord sélectionner un événement.",
    "No upcoming events.": "Aucun événement à venir.",
    "No events on this date. Double-click any day to add one.": "Aucun événement à cette date. Double-cliquez sur un jour pour en ajouter.",
    "All Day": "Toute la journée",
    "Sun": "Dim", "Mon": "Lun", "Tue": "Mar", "Wed": "Mer", "Thu": "Jeu", "Fri": "Ven", "Sat": "Sam",
    "Sunday": "Dimanche", "Monday": "Lundi", "Tuesday": "Mardi", "Wednesday": "Mercredi", "Thursday": "Jeudi",
    "Friday": "Vendredi", "Saturday": "Samedi",
    "Jan": "janv.", "Feb": "févr.", "Mar": "mars", "Apr": "avr.", "May": "mai", "Jun": "juin", "Jul": "juil.",
    "Aug": "août", "Sep": "sept.", "Oct": "oct.", "Nov": "nov.", "Dec": "déc.",
    "January": "janvier", "February": "février", "March": "mars", "April": "avril", "June": "juin", "July": "juillet",
    "August": "août", "September": "septembre", "October": "octobre", "November": "novembre", "December": "décembre",
    # ---- inventory ---------------------------------------------------------------------------------
    "<b>Categories:</b>": "<b>Catégories :</b>", "  + Add Item": "  + Ajouter un article", "Inventory Items": "Articles en inventaire",
    "Stock Status": "État des stocks", "Low Stock Alerts": "Alertes de stock faible", "Value by Category": "Valeur par catégorie",
    "Tracked supplies": "Fournitures suivies", "Total stock value": "Valeur totale du stock", "Allocated stock": "Stock alloué",
    "Check shelf life": "Vérifier la durée de conservation", "Delete item": "Supprimer l'article",
    "Export Inventory CSV": "Exporter l'inventaire en CSV", "Track and Manage Your Farm Supplies": "Suivez et gérez vos fournitures agricoles",
    "Be Ready,\nFarm Productively!": "Soyez prêt,\nExploitez efficacement !", "Total Items": "Total des articles", "Total Value": "Valeur totale",
    "Needs reorder": "À réapprovisionner", "Healthy levels": "Niveaux sains", "Reorder soon": "À réapprovisionner bientôt",
    "Select an item": "Sélectionnez un article", "Please select an inventory row first.": "Veuillez d'abord sélectionner un article.",
    "All stock levels are healthy.": "Tous les niveaux de stock sont corrects.", "No inventory recorded yet.": "Aucun inventaire enregistré.",
    # ---- login ---------------------------------------------------------------------------------------
    "© 2026 GreenGrow. All Rights Reserved.": "© 2026 GreenGrow. Tous droits réservés.", "GreenGrow - Secure Login": "GreenGrow - Connexion sécurisée",
    "Welcome Back!": "Bon retour !", "<i>Secure Access to Your Farm Management System</i>": "<i>Accès sécurisé à votre système de gestion agricole</i>",
    "Manage your farm, monitor your crops,\nand grow your business with confidence.": "Gérez votre exploitation, suivez vos cultures\net développez votre activité en toute confiance.",
    "Secure & Reliable (PBKDF2-SHA256)": "Sûr et fiable (PBKDF2-SHA256)", "Role-Based Access Control": "Contrôle d'accès par rôle",
    "Built for Modern Farming": "Conçu pour l'agriculture moderne", "Secure Login": "Connexion sécurisée",
    "Only authorized users can access this system": "Seuls les utilisateurs autorisés peuvent accéder à ce système",
    "Enter your username or email": "Saisissez votre nom d'utilisateur ou e-mail", "Username or email": "Nom d'utilisateur ou e-mail",
    "Enter your password": "Saisissez votre mot de passe", "Remember Me": "Se souvenir de moi", "Forgot Password?": "Mot de passe oublié ?",
    "→   Sign In": "→   Se connecter", "✔  Your data is protected and secure": "✔  Vos données sont protégées et sécurisées",
    "Password Reset": "Réinitialisation du mot de passe",
    "Please contact your GreenGrow Administrator to reset your password.": "Veuillez contacter votre administrateur GreenGrow pour réinitialiser votre mot de passe.",
    "PostgreSQL Connection Settings...": "Paramètres de connexion PostgreSQL...", "A Sustainable Tomorrow": "Un avenir durable",
    "<b>Grow Smarter,<br>Farm Better</b>": "<b>Cultivez malin,<br>Exploitez mieux</b>",
    "Please enter both username/email and password.": "Veuillez saisir le nom d'utilisateur/e-mail et le mot de passe.",
    "Invalid username/email or password.": "Nom d'utilisateur/e-mail ou mot de passe invalide.",
    "This user account is disabled. Contact your administrator.": "Ce compte est désactivé. Contactez votre administrateur.",
    "Current password is incorrect.": "Le mot de passe actuel est incorrect.",
    "New password and confirmation do not match.": "Le nouveau mot de passe et sa confirmation ne correspondent pas.",
    "New password must differ from the current password.": "Le nouveau mot de passe doit être différent de l'actuel.",
    "Only Administrators can delete user accounts.": "Seuls les administrateurs peuvent supprimer des comptes.",
    "You cannot delete your own active account.": "Vous ne pouvez pas supprimer votre propre compte actif.",
    "Cannot delete the last active Administrator account.": "Impossible de supprimer le dernier compte administrateur actif.",
    # ---- database dialog (shown only when the DB cannot be reached) ----------------------------------
    "GreenGrow - PostgreSQL Connection": "GreenGrow - Connexion PostgreSQL",
    "Enter the settings of the PostgreSQL database you created in pgAdmin.": "Saisissez les paramètres de la base PostgreSQL créée dans pgAdmin.",
    "Test connection": "Tester la connexion", "Create tables": "Créer les tables", "Load sample data": "Charger les données d'exemple",
    "Save && Connect": "Enregistrer et se connecter", "Host": "Hôte", "Port": "Port", "Database": "Base de données", "User": "Utilisateur",
    "Connected": "Connecté", "PostgreSQL connection successful.": "Connexion PostgreSQL réussie.", "Connection failed": "Échec de la connexion",
    "All GreenGrow tables created/verified.": "Toutes les tables GreenGrow ont été créées/vérifiées.",
    "Demo data & default user accounts loaded.": "Données de démonstration et comptes par défaut chargés.",
    # ---- dialogs ---------------------------------------------------------------------------------------
    "Account is active": "Le compte est actif", "Username *": "Nom d'utilisateur *", "Full name *": "Nom complet *", "Role *": "Rôle *",
    "Password *": "Mot de passe *", "Edit Profile": "Modifier le profil", "Edit User Account": "Modifier le compte utilisateur",
    "Create New User": "Créer un utilisateur", "Leave blank to keep current": "Laisser vide pour conserver l'actuel",
    "Minimum 4 characters": "Minimum 4 caractères", "Could not save user": "Impossible d'enregistrer l'utilisateur",
    "Could not update profile": "Impossible de mettre à jour le profil",
    # ---- settings page ---------------------------------------------------------------------------------
    "Manage your system preferences, account security, and user roles": "Gérez les préférences du système, la sécurité du compte et les rôles",
    "Customize. Control.\nOptimize!": "Personnalisez. Contrôlez.\nOptimisez !", "Account Information": "Informations du compte",
    "Change Photo": "Changer la photo", "Security Settings": "Paramètres de sécurité", "Current password": "Mot de passe actuel",
    "New password (min 4 chars)": "Nouveau mot de passe (min. 4 car.)", "Confirm new password": "Confirmer le nouveau mot de passe",
    "Current Password": "Mot de passe actuel", "New Password": "Nouveau mot de passe", "Confirm Password": "Confirmer le mot de passe",
    "Change Password": "Changer le mot de passe", "Farm Settings": "Paramètres de l'exploitation", "Farm Name": "Nom de l'exploitation",
    "Farm Location": "Localisation de l'exploitation", "Farm Size (Hectares)": "Superficie (hectares)", "Contact Email": "E-mail de contact",
    "Save Settings": "Enregistrer les paramètres", "System Preferences": "Préférences du système", "Save Preferences": "Enregistrer les préférences",
    "Data Management": "Gestion des données", "User Accounts & Roles": "Comptes utilisateurs et rôles", "Notifications": "Notifications",
    "System Information": "Informations système", "Danger Zone": "Zone sensible",
    "Session & account controls. Logging out returns to the Secure Login screen.": "Contrôles de session et de compte. La déconnexion ramène à l'écran de connexion sécurisée.",
    "Log Out  (Sign out from GreenGrow)": "Se déconnecter  (quitter GreenGrow)", "Choose profile photo": "Choisir une photo de profil",
    "Current session": "Session en cours", "Your password has been updated securely (PBKDF2-SHA256).": "Votre mot de passe a été mis à jour en toute sécurité (PBKDF2-SHA256).",
    "Save Farm Backup": "Enregistrer la sauvegarde", "Delete User": "Supprimer l'utilisateur",
    "Sign out of GreenGrow and return to the login screen?": "Se déconnecter de GreenGrow et revenir à l'écran de connexion ?",
    "Language": "Langue", "Timezone": "Fuseau horaire", "Date Format": "Format de date", "Time Format": "Format de l'heure",
    "Currency": "Devise", "Theme": "Thème", "12 Hour": "12 heures", "24 Hour": "24 heures", "Light Mode": "Mode clair", "Soft Mint": "Menthe douce",
    "Backup Your Data": "Sauvegarder vos données", "Download a ZIP archive of all farm tables.": "Télécharger une archive ZIP de toutes les tables.",
    "Backup Now": "Sauvegarder", "Reload Data": "Recharger les données", "Refresh cached records from PostgreSQL.": "Actualiser les enregistrements depuis la base de données.",
    "Reload Now": "Recharger", "+ Add User": "+ Ajouter un utilisateur", "Task Reminders": "Rappels de tâches", "Harvest Alerts": "Alertes de récolte",
    "Climate Alerts": "Alertes climatiques", "System Updates": "Mises à jour du système", "Seasonal Farming Tips": "Conseils agricoles saisonniers",
    "Profile photo": "Photo de profil", "That picture could not be opened. Please choose a PNG or JPG image.": "Impossible d'ouvrir cette image. Choisissez une image PNG ou JPG.",
    "Farm settings have been saved.": "Les paramètres de l'exploitation ont été enregistrés.", "System preferences updated.": "Préférences du système mises à jour.",
    "Backup Complete": "Sauvegarde terminée", "Reloaded": "Rechargé", "All records refreshed from PostgreSQL.": "Tous les enregistrements ont été actualisés.",
    "Select a user": "Sélectionnez un utilisateur", "Please select a user row first.": "Veuillez d'abord sélectionner un utilisateur.",
    "Password not changed": "Mot de passe non modifié", "Backup failed": "Échec de la sauvegarde", "Reload failed": "Échec du rechargement",
    "Cannot delete user": "Impossible de supprimer l'utilisateur", "No email set": "Aucun e-mail", "No phone set": "Aucun téléphone",
    "Language changed": "Langue modifiée", "Change language now?": "Changer de langue maintenant ?",
    "Restarting the workspace to apply the new language...": "Redémarrage de l'espace de travail pour appliquer la langue...",
    "Your system is up to date!": "Votre système est à jour !", "Online": "En ligne",
    # ---- misc ---------------------------------------------------------------------------------------------
    "Account": "Compte", "Security": "Sécurité", "Preferences": "Préférences",
    # ---- detail views ------------------------------------------------------------------------
    "Click to view details": "Cliquer pour voir les détails", "Click to view the full picture": "Cliquer pour voir l'image en grand",
    "Growth": "Croissance", "Grown in": "Cultivé dans",
    "Open tasks at this location": "Tâches ouvertes à cet emplacement", "No open tasks at this location.": "Aucune tâche ouverte à cet emplacement.",
    "No harvests recorded for this crop yet.": "Aucune récolte enregistrée pour cette culture.",
    "Crops growing here": "Cultures présentes ici", "No crops are planted here at the moment.": "Aucune culture n'est plantée ici actuellement.",
    "Latest climate reading": "Dernière mesure climatique", "No climate readings yet.": "Aucune mesure climatique pour le moment.",
    "Edit this record and its picture": "Modifier cet enregistrement et son image",
    "Area (hectares)": "Surface (hectares)",
    # ---- picture upload / replacement ------------------------------------------------------
    "Change image": "Changer l'image", "Choose new image...": "Choisir une nouvelle image...",
    "Choose image...": "Choisir une image...", "Use default image": "Utiliser l'image par défaut",
    "Choose a new image": "Choisir une nouvelle image", "Image": "Image", "Pictures": "Images",
    "No picture": "Aucune image", "Sidebar picture": "Image du menu latéral", "Login background": "Arrière-plan de connexion",
    "Replace this banner picture with one from your computer": "Remplacer cette image de bannière par une image de votre ordinateur",
    "Pick a picture from your computer to replace the current one": "Choisissez une image sur votre ordinateur pour remplacer l'actuelle",
    "Go back to the picture that came with GreenGrow": "Revenir à l'image fournie avec GreenGrow",
    "Using your own picture.": "Votre propre image est utilisée.", "Using the built-in picture.": "L'image intégrée est utilisée.",
    "New picture selected - press Save to keep it.": "Nouvelle image sélectionnée - appuyez sur Enregistrer pour la conserver.",
    "Built-in picture will be used after you press Save.": "L'image intégrée sera utilisée après l'enregistrement.",
    "The picture was replaced and is saved for next time.": "L'image a été remplacée et sera conservée au prochain démarrage.",
    "That file could not be found.": "Ce fichier est introuvable.",
    "Please choose a PNG, JPG, WEBP or BMP picture.": "Veuillez choisir une image PNG, JPG, WEBP ou BMP.",
    "That picture is larger than 60 MB. Please choose a smaller file.": "Cette image dépasse 60 Mo. Veuillez choisir un fichier plus petit.",
    "Replace a banner, the sidebar picture or the login background with a picture from your computer. Crop, greenhouse and field pictures are changed from their Edit buttons.":
        "Remplacez une bannière, l'image du menu latéral ou l'arrière-plan de connexion par une image de votre ordinateur. Les images des cultures, serres et champs se changent avec leurs boutons Modifier.",
}

# ---------------------------------------------------------------------------------------------
# Sentences with variable parts.  Group values are translated too when they are known phrases.
# ---------------------------------------------------------------------------------------------
FR.update({
    "Notifications": "Notifications",
    "Refresh cached records from the database.": "Actualiser les enregistrements depuis la base de données.",
    "All records refreshed from the database.": "Tous les enregistrements ont été actualisés depuis la base de données.",
    "Maintenance": "Maintenance", "Inspection": "Inspection", "Normal": "Normal", "Excellent": "Excellent",
    "Standard": "Standard", "Satisfaction": "Satisfaction", "Transactions": "Transactions",
    "Total": "Total", "Total kg": "Total kg", "Port": "Port",
    "in stock": "en stock", "low stock": "stock bas", "on leave": "en congé", "at risk": "à risque",
    "needs attention": "à surveiller", "out of stock": "rupture de stock", "farm manager": "chef d'exploitation",
    "Manager": "Gestionnaire", "Application Version:": "Version de l'application :",
    "GreenGrow v2.0": "GreenGrow v2.0",
    "Active Role:": "Rôle actif :", "Last Login:": "Dernière connexion :", "Server Status:": "État du serveur :",
})


_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(p), t) for p, t in (
        # validation messages (models)
        (r"(.+) is required\.", "Le champ « {1} » est obligatoire."),
        (r"(.+) has an invalid value\.", "Le champ « {1} » a une valeur invalide."),
        (r"(.+) must be one of: (.+)\.", "Le champ « {1} » doit avoir l'une des valeurs suivantes : {2}."),
        (r"(.+) must be at least (.+)\.", "Le champ « {1} » doit être d'au moins {2}."),
        (r"Username '(.+)' is already taken\.", "Le nom d'utilisateur « {1} » est déjà pris."),
        (r"Email '(.+)' is already registered\.", "L'e-mail « {1} » est déjà enregistré."),
        # dialogs
        (r"Add (.+)", "Ajouter : {1}"), (r"Edit (.+)", "Modifier : {1}"),
        (r"Delete '(.+)'\?", "Supprimer « {1} » ?"), (r"Delete user '(.+)' \((.+)\)\?", "Supprimer l'utilisateur « {1} » ({2}) ?"),
        (r"Role '(.+)' has read-only access", "Le rôle « {1} » a un accès en lecture seule"),
        (r"Role '(.+)' cannot create records\.", "Le rôle « {1} » ne peut pas créer d'enregistrements."),
        (r"Search (.+)\.\.\.", "Rechercher : {1}..."), (r"(.+) Records", "Enregistrements – {1}"),
        # counters
        (r"Showing (\d+) of (\d+) record\(s\)", "Affichage de {1} sur {2} enregistrement(s)"),
        (r"Showing (\d+) of (\d+) inventory item\(s\)", "Affichage de {1} sur {2} article(s) en inventaire"),
        (r"Saved (\d+) record\(s\) to\n(.+)", "{1} enregistrement(s) enregistré(s) dans\n{2}"),
        (r"Saved (\d+) item\(s\) to\n(.+)", "{1} article(s) enregistré(s) dans\n{2}"),
        (r"Saved (\d+) event\(s\) to\n(.+)", "{1} événement(s) enregistré(s) dans\n{2}"),
        (r"Saved backup archive to:\n(.+)", "Archive de sauvegarde enregistrée dans :\n{1}"),
        (r"(\d+) CSV files saved to\n(.+)", "{1} fichiers CSV enregistrés dans\n{2}"),
        (r"(\d+) active", "{1} actifs"), (r"↑ (\d+) active", "↑ {1} actifs"), (r"↑ (\d+) types", "↑ {1} types"),
        (r"(\d+) pending today", "{1} en attente aujourd'hui"), (r"(\d+) expenses", "{1} dépenses"),
        (r"(.+) kg sold", "{1} kg vendus"), (r"(.+)% margin", "{1} % de marge"), (r"(\d+)d ago", "il y a {1} j"),
        (r"(\d+)% active", "{1} % actifs"), (r"↑ (\d+)% active", "↑ {1} % actifs"), (r"↑ (\d+)% of items", "↑ {1} % des articles"),
        (r"(\d+)% available", "{1} % disponibles"), (r"(.+) tons", "{1} tonnes"),
        (r"(\d+) harvest sales", "{1} ventes de récolte"), (r"(\d+) expense items", "{1} dépenses"),
        (r"(.+) kg total", "{1} kg au total"), (r"(\d+)/(\d+) tasks done", "{1}/{2} tâches terminées"),
        (r"\+(\d+) more", "+{1} de plus"), (r"(\d+) item\(s\)", "{1} article(s)"), (r"Only (.+)", "Seulement {1}"),
        (r"(\d+) lux", "{1} lx"), (r"(.+) ppm", "{1} ppm"), (r"(.+) m²", "{1} m²"),
        (r"Code: (.+)", "Code : {1}"), (r"(.+) Soil", "Sol {1}"),
        (r"Area: <b>(.+) m²</b><br>Focus: <b>(.+)</b>", "Surface : <b>{1} m²</b><br>Culture : <b>{2}</b>"),
        (r"(.+)<br>Area: (.+) ha<br>Soil: (.+)", "{1}<br>Surface : {2} ha<br>Sol : {3}"),
        (r"Planted: (.+?)\s+·\s+Harvest: (.+)", "Planté : {1}  ·  Récolte : {2}"),
        (r"(✉  |☎  |📍 )(.+)", "{1}{2}"),
        (r"Schedule – (.+)", "Programme – {1}"), (r"(.+) · (.+)", "{1} · {2}"),
        (r"(\d+) Alerts", "{1} alertes"),
        # dashboard activity feed
        (r"Harvest recorded – (.+) kg \((.+)\)", "Récolte enregistrée – {1} kg ({2})"),
        (r"Expense recorded – (.+)", "Dépense enregistrée – {1}"), (r"Crop planted – (.+)", "Culture plantée – {1}"),
        (r"Task completed – (.+)", "Tâche terminée – {1}"),
        # alert popup
        (r"• Low Stock: (.+) \((.+) left\)", "• Stock faible : {1} ({2} restant)"),
        (r"• Task Due: (.+) \((.+)\)", "• Tâche due : {1} ({2})"), (r"• Overdue Event: (.+) \((.+)\)", "• Événement en retard : {1} ({2})"),
        # status bar
        (r"(.+)  ·  Signed in as (.+)  ·  PostgreSQL Connected · Your data stays on your own database",
         "{1}  ·  Connecté en tant que {2}  ·  Vos données restent sur votre propre base de données"),
        (r"Signed in as <b>(.+)</b> \((.+)\)\.<br><span style='(.+)'>Only Administrators can create or remove user accounts\.</span>",
         "Connecté en tant que <b>{1}</b> ({2}).<br><span style='{3}'>Seuls les administrateurs peuvent créer ou supprimer des comptes.</span>"),
        # settings: system information block
        (r"<b>Application Version:</b> (.+)<br><b>Database Engine:</b> (.+)<br><b>Active Role:</b> (.+)<br><b>Last Login:</b> (.+)<br><b>Server Status:</b> (.+)",
         "<b>Version de l'application :</b> {1}<br><b>Moteur de base de données :</b> {2}<br><b>Rôle actif :</b> {3}<br><b>Dernière connexion :</b> {4}<br><b>État du serveur :</b> {5}"),
        (r"<b>Application Version:</b> (.+)<br><b>Database Engine:</b> (.+)", "<b>Version de l'application :</b> {1}<br><b>Moteur de base de données :</b> {2}"),
        (r"● Online", "● En ligne"),
        # key insights (reports.py)
        (r"Total harvest revenue reached \$(.+) with a (.+)% profit margin\.", "Le chiffre d'affaires des récoltes a atteint {1} $ avec une marge bénéficiaire de {2} %."),
        (r"(.+) is your top-earning crop \(\$(.+)\)\.", "{1} est votre culture la plus rentable ({2} $)."),
        (r"Highest harvest volume: (.+) \((.+) kg\)\.", "Plus gros volume de récolte : {1} ({2} kg)."),
        (r"(\d+) inventory item\(s\) are at or below reorder level\.", "{1} article(s) en inventaire sont au seuil de réapprovisionnement ou en dessous."),
        (r"(\d+) task\(s\) are currently pending or scheduled\.", "{1} tâche(s) sont actuellement en attente ou planifiées."),
        # text report lines
        (r"Generated: (.+)", "Généré le : {1}"), (r"  Total revenue : (.+)", "  Chiffre d'affaires : {1}"),
        (r"  Total expenses: (.+)", "  Total des dépenses : {1}"), (r"  Net profit    : (.+)", "  Bénéfice net      : {1}"),
        (r"  Profit margin : (.+)", "  Marge bénéficiaire : {1}"), (r"  Total items   : (.+)", "  Total des articles : {1}"),
        (r"  Total value   : (.+)", "  Valeur totale      : {1}"), (r"  Low stock     : (.+)", "  Stock faible       : {1}"),
        (r"  No harvests recorded", "  Aucune récolte enregistrée"), (r"  No expenses recorded", "  Aucune dépense enregistrée"),
        (r"  No tasks recorded", "  Aucune tâche enregistrée"),
        # dates:  "05 Mar", "05 Mar 2026", "Mar 05, 2026", "March 2026", "March 05, 2026"
        (r"(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)( \d{4})?", "{1} {2}{3}"),
        (r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{1,2}), (\d{4})", "{2} {1} {3}"),
        (r"(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2}), (\d{4})", "{2} {1} {3}"),
        (r"(January|February|March|April|May|June|July|August|September|October|November|December) (\d{4})", "{1} {2}"),
        (r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (\d{1,2}), (\d{4}) (\d{2}:\d{2})", "{2} {1} {3} {4}"),
    )
]

_TAG = re.compile(r"(<[^>]*>)")
_ACCEL = re.compile(r"&(?!&)")  # Qt mnemonic marker, e.g. "&Yes"


@lru_cache(maxsize=16384)
def _translate(text: str) -> str:
    # 1. exact match
    hit = FR.get(text)
    if hit is not None:
        return hit
    stripped = text.strip()
    # 2. surrounding spaces (e.g. " Alerts", " active")
    if stripped != text:
        lead = text[: len(text) - len(text.lstrip())]
        trail = text[len(text.rstrip()):]
        return lead + _translate(stripped) + trail if stripped else text
    # 3. Qt mnemonics ("&Yes" -> "&Oui")
    if "&" in text and _ACCEL.search(text):
        plain = _ACCEL.sub("", text)
        out = _translate(plain)
        if out != plain:
            return "&" + out
    # 4. whole-sentence patterns (tried before splitting so multi-part sentences keep their shape)
    out = _apply_patterns(text)
    if out is not None:
        return out
    # 5. rich text: translate the text between tags
    if "<" in text and ">" in text:
        parts = _TAG.split(text)
        new = [p if p.startswith("<") and p.endswith(">") else _translate(p) if p.strip() else p for p in parts]
        joined = "".join(new)
        if joined != text:
            return joined
    # 6. multi-line text: translate line by line
    if "\n" in text:
        return "\n".join(_translate(line) if line.strip() else line for line in text.split("\n"))
    return text


def _apply_patterns(text: str) -> str | None:
    for rx, template in _PATTERNS:
        m = rx.fullmatch(text)
        if not m:
            continue
        groups = {str(i): _tr_group(g) for i, g in enumerate(m.groups(), start=1) if g is not None}
        groups.setdefault("1", "")
        out = template
        for key, val in groups.items():
            out = out.replace("{" + key + "}", val)
        out = re.sub(r"\{\d\}", "", out)
        return out
    return None


def _tr_group(value: str) -> str:
    """Translate a captured piece: a known phrase, a lower-case phrase, a comma list of phrases, or keep it (names, numbers)."""
    if not value:
        return value
    out = _translate(value)
    if out != value:
        return out
    cap = value[:1].upper() + value[1:]
    if cap != value:  # "greenhouses" -> "serres"
        hit = _translate(cap)
        if hit != cap:
            return hit[:1].lower() + hit[1:]
    if ", " in value:
        return ", ".join(_translate(v) for v in value.split(", "))
    return value


def tr_text_report(text: str) -> str:
    """Translate a multi-line plain-text report (used when saving the .txt farm report)."""
    return tr(text) if _FRENCH else text


# ---- PDF / Word export window and multi-delete notifications ----------------------------------------------
FR.update({
    "Export": "Exporter", "Export Report": "Exporter le rapport", "Export All Data": "Exporter toutes les données",
    "Export to PDF or Word (selected rows or all records)": "Exporter en PDF ou Word (lignes sélectionnées ou tous les enregistrements)",
    "Choose a format and which records to include.": "Choisissez un format et les enregistrements à inclure.",
    "Format": "Format", "Records": "Enregistrements", "Layout": "Mise en page",
    "PDF (print-ready)": "PDF (prêt à imprimer)", "Word (DOCX)": "Word (DOCX)", "CSV (spreadsheet)": "CSV (tableur)",
    "Plain text (.txt)": "Texte brut (.txt)",
    "Table (one row per record)": "Tableau (une ligne par enregistrement)",
    "Full details (one card per record)": "Détails complets (une fiche par enregistrement)",
    "There are no records to export.": "Aucun enregistrement à exporter.", "Export failed": "Échec de l'exportation",
    "Export the Detailed Farm Report as PDF, Word or Excel, using your actual farm records":
        "Exporter le rapport détaillé en PDF, Word ou Excel, à partir de vos données réelles",
    "Select all": "Tout sélectionner", "Delete selected": "Supprimer la sélection",
    "Select this notification": "Sélectionner cette notification",
    "Delete notifications": "Supprimer les notifications",
})


# ---- Worker / Farmer performance, attendance and reports ---------------------------------------------------
FR.update({
    "Performance": "Performance", "Reports": "Rapports", "Performance & reports": "Performance et rapports",
    "Performance & activity": "Performance et activités", "Daily performance": "Performance quotidienne",
    "Activities": "Activités", "Attendance": "Présence", "Assigned tasks": "Tâches assignées",
    "Hours Worked": "Heures travaillées", "Productivity": "Productivité", "Performance Rating": "Note de performance",
    "Overall Score": "Score global", "Tasks Done": "Tâches terminées", "Avg Rating": "Note moyenne",
    "Period": "Période", "From": "Du", "To": "Au", "Last 7 days": "7 derniers jours", "Last 30 days": "30 derniers jours",
    "Last 90 days": "90 derniers jours", "This month": "Ce mois-ci", "All time": "Toute la période",
    "Custom range": "Période personnalisée", "+ Add activity": "+ Ajouter une activité",
    "+ Add attendance": "+ Ajouter une présence", "Export report (PDF / Excel)": "Exporter le rapport (PDF / Excel)",
    "overall performance report": "rapport de performance global", "ranked by overall score": "classés par score global",
    "Daily team performance": "Performance quotidienne de l'équipe", "Open selected": "Ouvrir la sélection",
    "Excel (XLSX)": "Excel (XLSX)", "Attendance record": "Registre de présence",
    "Assigned tasks and progress": "Tâches assignées et progression",
    "Double-click a row to open that person's detailed performance.":
        "Double-cliquez sur une ligne pour ouvrir la performance détaillée de la personne.",
    "Activities & performance records": "Activités et évaluations de performance",
    "Performance (last 30 days)": "Performance (30 derniers jours)",
})
