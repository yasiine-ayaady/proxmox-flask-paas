# Réalisation d’un PaaS privé avec Proxmox VE

**Rapport de projet académique**

**Étudiant :** Ayadi Yassine — GLSI3, C1

**Matière :** Virtualisation et Cloud

**Dépôt GitHub du projet :** [proxmox-flask-paas](https://github.com/yasiine-ayaady/proxmox-flask-paas)

**Date :** 10 décembre 2026

## Résumé

Ce projet consiste à réaliser une première version d’une plateforme en tant que service (PaaS) privée reposant sur Proxmox VE. L’objectif est de permettre le déploiement d’une application Flask à partir d’un formulaire web, sans créer manuellement chaque machine virtuelle.

La plateforme développée associe une interface Flask, Terraform, l’API Proxmox, un modèle Ubuntu configuré avec Cloud-Init et un script d’installation. Après correction de plusieurs problèmes liés aux clones, au stockage, à Cloud-Init et à l’espace disque, le déploiement a abouti : l’application du dépôt GitHub public obintui10/flask-webapp-demo a été exécutée dans une VM et sa page « Hello, World! » a été ouverte depuis le réseau du laboratoire.

## Contexte et objectifs

La gestion manuelle de machines pour chaque nouvelle application demande plusieurs opérations répétitives : créer une VM, configurer son réseau, installer les dépendances et démarrer le service web. Le projet automatise ce parcours dans un environnement académique.

Les objectifs retenus étaient de :

- proposer un formulaire simple pour décrire une application Flask;
- valider le dépôt, la branche et le point d’entrée;
- allouer une adresse IP à partir d’une plage définie;
- créer une machine Ubuntu sur Proxmox par clonage d’un modèle Cloud-Init;
- installer et lancer l’application automatiquement;
- afficher l’état du déploiement et ses journaux;
- supprimer les ressources créées avec Terraform.

La version livrée vise un parcours Flask complet. Elle ne prétend pas encore gérer plusieurs langages ou constituer une plateforme prête pour la production.

## Environnement et architecture

L’environnement de laboratoire comprend un cluster Proxmox VE, dont le nœud utilisé pour les déploiements est pve. Le modèle VM 106 est une image Ubuntu 24.04 configurée avec Cloud-Init. Les clones utilisent le stockage zfs-tp et le bridge vmbr0. Les machines créées pour les applications disposent d’un cœur CPU et de 1 Gio de mémoire.

Les principaux composants sont :

| Composant | Rôle |
|---|---|
| Flask et Python | Interface locale, API et suivi des demandes |
| Terraform | Création, configuration et suppression des machines virtuelles |
| Fournisseur bpg/proxmox | Communication avec l’API de Proxmox VE |
| Proxmox VE | Hébergement des VM et gestion du stockage et du réseau |
| Ubuntu Cloud-Init | Modèle cloné et personnalisé au premier démarrage |
| Git, Python et pip | Récupération du dépôt et installation de l’application |
| Gunicorn et systemd | Exécution et redémarrage du service Flask |
| Nginx | Réception des requêtes HTTP et transfert vers Gunicorn |

Le flux de déploiement est le suivant :

1. L’utilisateur saisit un nom, un dépôt GitHub public, une branche et un point d’entrée.
2. L’application vérifie les paramètres et choisit une adresse libre dans le pool IPv4.
3. Un espace de travail Terraform est préparé pour la demande.
4. Terraform clone le modèle 106 et configure le réseau de la VM.
5. Cloud-Init fournit la configuration initiale à Ubuntu.
6. Le script installe les paquets nécessaires, clone le dépôt, crée un environnement Python et configure Gunicorn.
7. systemd lance l’application et Nginx la rend accessible en HTTP.
8. Le tableau de bord affiche le résultat et les journaux.

Les clés SSH, le jeton Proxmox, les journaux, les demandes locales et les états Terraform restent dans les fichiers locaux exclus de Git.

## Résultat obtenu

Le déploiement final, nommé flask-demo-project dans le tableau de bord, utilise le dépôt public suivant :

- Dépôt : https://github.com/obintui10/flask-webapp-demo
- Branche : main
- Point d’entrée : app:app
- Nœud Proxmox : pve
- VM créée : 107
- Adresse privée : 192.168.64.50
- État affiché : En ligne

La page de l’application a été ouverte avec succès et affichait « Hello, World! ». Ce résultat confirme le fonctionnement du parcours complet entre l’interface, Terraform, Proxmox, le script de provisionnement et le service Flask.

## Captures du déploiement

![Tableau de bord PaaS affichant l’application flask-demo-project en ligne, la VM 107 et les journaux Terraform.](captures/01-tableau-de-bord-deploiement.png)

*Figure 1 — Tableau de bord de la plateforme après le déploiement réussi.*

![Application Flask déployée sur la VM, affichant le message Hello, World! dans le navigateur.](captures/02-application-flask-hello-world.png)

*Figure 2 — Page d’accueil de l’application Flask déployée.*

![Interface Proxmox VE montrant la VM 107 en fonctionnement sur le nœud pve.](captures/03-vm-107-proxmox.png)

*Figure 3 — Vue Proxmox VE de la machine virtuelle créée pour l’application.*

## Difficultés rencontrées et solutions

### Transmission du jeton Terraform sous Windows

Lors du premier lancement, Terraform ne recevait pas correctement la variable sensible attendue sous le nom TF_VAR_api_token. Windows normalisait la casse de la variable d’environnement, alors que le processus Terraform lancé par l’application attendait cette forme précise.

J’ai corrigé la préparation de l’environnement du processus enfant pour supprimer les variantes de casse et transmettre le jeton sous le nom exact attendu par Terraform. Le jeton n’est pas inscrit dans le dépôt Git.

### Stockage associé aux clones liés

Une première configuration Terraform transmettait un stockage directement dans le bloc du clone. Proxmox a refusé la demande avec une erreur indiquant que le paramètre de stockage n’était pas accepté pour les clones liés.

J’ai retiré ce paramètre du bloc clone et conservé le stockage là où il est nécessaire pour l’initialisation Cloud-Init. Le clonage du modèle a ensuite fonctionné.

### Suppression bloquée par le stockage iSCSI hors ligne

La suppression d’une première VM a échoué parce que Proxmox signalait que truenas-iscsi était hors ligne. La configuration de la VM applicative montrait pourtant son disque sur zfs-tp. Le stockage TrueNAS a été remis en ligne, ce qui a permis à Terraform de supprimer la VM 107.

L’inventaire a également révélé que la VM 102, nommée test-iscsi, possède un disque de 4 Go sur truenas-lvm. J’ai donc laissé TrueNAS en place et en ligne afin de préserver cette dépendance pendant le déploiement du projet.

### Espace disque insuffisant pendant le premier démarrage Ubuntu

Le disque virtuel du modèle avait une capacité de 3,5 Gio et la partition racine d’Ubuntu environ 2,5 Gio. Cloud-Init tentait une mise à niveau générale des paquets au premier démarrage. L’opération a manqué d’espace lors de l’installation de snapd et s’est arrêtée avec l’erreur « No space left on device ».

J’ai désactivé la mise à niveau automatique du modèle avec ciupgrade=0, puis régénéré son disque Cloud-Init. Le script de déploiement garde sa propre installation des paquets requis par l’application.

### Code de sortie de Cloud-Init malgré un état terminé

Après désactivation de la mise à niveau, Cloud-Init indiquait status: done, mais retournait le code 2 à cause d’un état dégradé et d’avertissements de compatibilité. Le script Bash utilise le mode strict; il interrompait donc le déploiement sur ce code non nul, avant même d’installer l’application.

J’ai modifié le script pour examiner le rapport détaillé lorsque la commande retourne un code non nul. Il poursuit si Cloud-Init est terminé et interrompt le déploiement si le statut n’est pas done. Cette vérification évite également de masquer une véritable erreur Cloud-Init.

### Fermeture des journaux dans l’interface

L’interface actualisait périodiquement toute la liste des applications. Le rendu recréait les panneaux de journaux ouverts et les refermait pendant la consultation.

J’ai changé l’actualisation pour comparer les données reçues et ne reconstruire la liste que lorsque son contenu change. Les journaux restent ainsi ouverts pendant la consultation.

### Adresse du dépôt GitHub

Une première saisie du dépôt était tronquée et omettait le dernier caractère du nom. La correction de l’URL vers le dépôt complet a permis de cloner la bonne application. Le déploiement final utilise l’adresse complète indiquée dans la section précédente.

## Sécurité et limites

Le prototype est destiné à un laboratoire et écoute sur l’ordinateur local. Le fichier .env, les clés SSH, les journaux, les demandes et les états Terraform sont exclus du dépôt Git.

Le jeton utilisé en laboratoire dispose de privilèges étendus et Terraform ne valide pas strictement le certificat TLS de Proxmox. Avant un usage réel, il faudrait employer un compte de service aux droits limités et un certificat reconnu.

Cette version déploie uniquement Flask depuis des dépôts GitHub publics, sur le nœud pve avec une plage IPv4 fixe. Elle ne fournit pas encore d’authentification, de rôles, de noms de domaine, de TLS public, de supervision, de haute disponibilité ou de conteneurs LXC.

## Évolutions envisagées

Les améliorations prioritaires sont la création d’un compte API limité, l’authentification du tableau de bord et l’utilisation d’un certificat TLS reconnu. La plateforme pourra ensuite prendre en charge d’autres environnements, une gestion plus robuste des adresses IP et des erreurs de nettoyage, ainsi que des tests automatisés et des sauvegardes.

## Conclusion

J’ai réalisé un premier PaaS fonctionnel pour les applications Flask sur Proxmox VE. La démonstration a créé la VM 107, installé l’application depuis GitHub et rendu sa page accessible à l’adresse privée 192.168.64.50. Les incidents rencontrés ont permis de corriger la configuration Terraform et Cloud-Init et d’identifier les limites de sécurité et de capacité à traiter avant un usage au-delà du laboratoire.

## Références

- Proxmox VE et fournisseur Terraform bpg/proxmox : [documentation Proxmox](https://pve.proxmox.com/pve-docs/), [documentation du fournisseur](https://registry.terraform.io/providers/bpg/proxmox/latest/docs).
- Cloud-Init et Flask : [documentation Cloud-Init](https://cloudinit.readthedocs.io/), [documentation Flask](https://flask.palletsprojects.com/).
- Serveur web : [documentation Gunicorn](https://docs.gunicorn.org/), [documentation Nginx](https://nginx.org/en/docs/).
- Application de démonstration : [dépôt GitHub](https://github.com/obintui10/flask-webapp-demo).
