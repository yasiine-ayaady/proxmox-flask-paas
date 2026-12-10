# PaaS privée avec Proxmox, Terraform et Flask

Prototype académique d’une plateforme de déploiement à la demande. Depuis une interface web locale, un utilisateur décrit une application Flask issue d’un dépôt GitHub public. La plateforme crée une machine virtuelle Ubuntu sur Proxmox avec Terraform, installe l’application et l’expose sur le réseau du laboratoire.

La version réalisée couvre le parcours Flask de bout en bout. Django, Node.js, Laravel, les sites statiques et les conteneurs LXC restent des évolutions possibles.

## Fonctions réalisées

- Formulaire de déploiement avec nom, dépôt, branche et point d’entrée Flask.
- Validation des paramètres et allocation d’une adresse IPv4 dans un pool configuré.
- Création d’une VM Ubuntu par clonage du modèle Cloud-Init avec Terraform.
- Installation de Git, Nginx, Python et Gunicorn.
- Exécution de l’application avec systemd et publication HTTP par Nginx.
- Suivi de l’état et des journaux dans le tableau de bord.
- Suppression d’une VM par Terraform.

## Architecture

~~~text
Navigateur local
      |
      v
Interface et API Flask
      |
      v
Terraform + fournisseur bpg/proxmox
      |
      v
API Proxmox VE
      |
      v
Clonage du modèle Ubuntu Cloud-Init
      |
      v
Git + environnement Python + Gunicorn + systemd + Nginx
      |
      v
Application Flask sur le réseau du laboratoire
~~~

L’application Flask locale conserve les demandes et les espaces de travail sous data/. Les espaces Terraform incluent leurs états locaux; ils sont exclus de Git.

## Prérequis

- Windows avec Python 3 et PowerShell.
- Terraform CLI 1.6 ou plus récent.
- Un accès API à Proxmox VE.
- Un modèle Ubuntu 24.04 préparé avec Cloud-Init.
- Un stockage et un bridge réseau accessibles depuis le nœud Proxmox.
- Un réseau IPv4 avec une plage d’adresses réservée à la plateforme.
- Un dépôt GitHub public contenant une application Flask et son point d’entrée.

Pour éviter une mise à niveau système volumineuse au premier démarrage des clones, le modèle de laboratoire utilise ciupgrade=0. Son disque virtuel doit fournir assez d’espace à Ubuntu et aux dépendances de l’application.

## Configuration locale

1. Depuis le dossier du projet, lancez .\run.ps1.
2. Le script crée .venv et, si nécessaire, copie .env.example vers .env.
3. Modifiez .env avec l’adresse réelle du serveur Proxmox, le nœud, l’identifiant du modèle, le stockage, le bridge, le réseau et la plage IP libres.
4. Fournissez un jeton API Proxmox dans TF_VAR_api_token.
5. Les clés SSH du projet sont conservées sous .local/ssh/.

Les adresses de .env.example utilisent le bloc de documentation 192.0.2.0/24. Elles ne correspondent pas à un réseau réel et doivent être remplacées. Ne publiez jamais .env, la clé privée SSH, les états Terraform ni les données locales.

## Démarrer la console

~~~powershell
.\run.ps1
~~~

Ouvrez ensuite http://127.0.0.1:5000. La console est configurée pour écouter sur l’interface locale de l’ordinateur.

## Déployer une application

Dans le formulaire, renseignez :

- un nom composé de minuscules, chiffres et tirets;
- l’URL HTTPS d’un dépôt GitHub public;
- la branche, généralement main;
- le point d’entrée Flask au format module:objet, par exemple app:app.

La plateforme alloue une adresse libre, prépare un espace Terraform, clone le modèle Cloud-Init et exécute le script de provisionnement à distance. Une fois le déploiement terminé, l’adresse HTTP apparaît sur la carte de l’application. Le bouton Supprimer lance terraform destroy pour la VM correspondante.

## Exemple réalisé

Le dépôt public obintui10/flask-webapp-demo a été déployé sur le nœud pve. Le tableau de bord a indiqué la VM 107 à l’adresse privée 192.168.64.50, et l’application a affiché sa page « Hello, World! ».

Le détail des étapes, des difficultés rencontrées et des limites actuelles se trouve dans docs/rapport_projet_paas.md.

## Sécurité et limites

Ce dépôt ne contient pas les secrets de l’environnement. Le jeton API, la clé privée SSH, les états Terraform, les journaux et les demandes locales sont exclus de Git.

Cette version reste une démonstration académique de laboratoire. Elle ne fournit pas encore d’authentification multi-utilisateur, de gestion de rôles, de domaines, de TLS, de supervision, de haute disponibilité ni de prise en charge d’autres environnements que Flask. Avant un usage réel, il faudrait notamment remplacer le jeton privilégié du laboratoire par un compte de service limité et valider le certificat TLS de Proxmox.
