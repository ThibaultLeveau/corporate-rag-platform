# FIN-07 · Frais de retour facturés deux fois

**Note de réconciliation du compte Océanide**

Contrôle de gestion · Basile Colin · 10 décembre 2026

> Le doublon de transport de la facture OC-614 représente 84 € HT. La correction est attendue sur le relevé de décembre.

## Origine du déséquilibre comptable

L’analyse des écritures du mois de novembre a révélé une anomalie récurrente sur le compte fournisseur Océanide. Cette société de location de vaisselle réemployable, active sur notre secteur Ouest, nous a adressé sa facture n° OC-614 le 28 novembre dernier. Le montant total s’élevait à 1 245,80 € TTC. Lors de la saisie initiale par l’équipe administrative, le montant a été validé sans réserve car il correspondait aux conditions contractuelles en vigueur.

Cependant, lors de la préparation du paiement du 5 décembre, le contrôle de gestion a détecté un écart de 84,00 € par rapport au budget prévisionnel de transport pour ce client. Cet écart ne provenait pas d’une variation du prix unitaire des vaisselles, mais d’une ligne de frais de retour anormale.

La facture OC-614 détaillait deux lignes distinctes pour le même service de logistique. La première ligne mentionnait « Retour vaisselle centre de Rezé » pour un montant de 42,00 € HT. La seconde ligne indiquait « Transport retour Cesson à Rezé » pour un montant identique de 42,00 € HT. Or, selon nos accords logistiques, Océanide est chargée de la collecte depuis notre centre de Rezé et de l’acheminement vers son propre lavage à Cesson. Le transport de Cesson à Rezé n’est pas à notre charge, mais à celle du fournisseur pour le reconditionnement de son parc. La duplication de cette ligne a donc créé une surfacturation de 84,00 € HT, soit 100,80 € TTC. Ce montant a été mis en litige immédiatement auprès de leur service commercial.

## Rapprochement des bons de livraison

Pour étayer notre réclamation, il était indispensable de reconstituer la chaîne de preuves physique. J’ai sollicité les équipes de terrain de Rezé pour récupérer les bons de livraison (BL) originaux des retours effectués entre le 15 et le 25 novembre. L’analyse de ces documents a permis de confirmer que la collecte avait bien eu lieu à notre dépôt de Rezé. Les chauffeurs Océanide ont signé les BL indiquant « Remise vaisselle sale à Océanide ». Aucune mention de transport additionnel n’apparaissait sur ces documents.

En parallèle, j’ai contacté le responsable logistique d’Océanide à Cesson pour obtenir les preuves de réception de la marchandise. Il m’a transmis les bons de réception internes datés du 20 novembre. Ces documents confirmaient que la vaisselle était arrivée directement à Cesson depuis Rezé, sans étape intermédiaire facturable à notre charge. La comparaison des dates et des lieux a permis de démontrer que le trajet mentionné dans la seconde ligne de la facture n’a jamais eu lieu dans le sens prétendu. Les copies des BL de Rezé et des bons de réception de Cesson ont été assemblées dans un dossier de litige. Cette démarche a pris deux jours ouvrés, ce qui explique le délai entre la détection et l’envoi de la mise en demeure.

## Erreur de regroupement dans le module ERP

L’investigation a révélé que l’erreur ne provenait pas d’une malveillance du fournisseur, mais d’un dysfonctionnement dans notre propre processus de saisie. L’analyse des logs de notre ERP a montré que la facture OC-614 avait été importée via une interface automatique. Le système de regroupement de lignes avait mal interprété les codes article. Le code « RET-REZE » et le code « TRS-CES-REZ » ont été fusionnés incorrectement lors d’une mise à jour récente du référentiel fournisseurs. Cette mise à jour, effectuée le 1er novembre pour optimiser les coûts logistiques, a créé une règle de rattachement erronée. Le système a donc dupliqué la ligne de transport pour tenir compte d’un trajet théorique qui n’existait plus.

Cette erreur technique a failli passer inaperçue car le montant total restait cohérent avec les moyennes historiques. C’est la rigidité de notre contrôle budgétaire mensuel qui a permis de détecter l’anomalie. Si nous n’avions pas effectué le rapprochement détaillé par poste de dépense, nous aurions payé cette somme sans questionner sa légitimité. Cette situation souligne l’importance de vérifier manuellement les lignes de frais variables lorsque des changements de paramétrage sont effectués. Le service informatique a corrigé la règle de regroupement le 7 décembre pour éviter que cette erreur ne se reproduise sur les factures suivantes.

## Contrôles approfondis sur les autres factures

Une fois l’erreur identifiée, j’ai élargi le périmètre de contrôle pour m’assurer que d’autres fournisseurs n’avaient pas bénéficié du même dysfonctionnement. J’ai extrait l’ensemble des factures de transport et de logistique reçues entre le 1er et le 30 novembre pour tous nos fournisseurs de vaisselle. Cette revue a porté sur 45 factures provenant de quatre sociétés différentes. L’objectif était de vérifier la cohérence entre les lignes de transport et les bons de livraison correspondants.

L’audit a permis d’identifier une seconde anomalie, moins critique mais significative. Sur la facture n° TR-2026-89 du fournisseur Atlantique Vaisselle, une ligne de frais de carburant exceptionnelle de 150,00 € HT avait été facturée sans justification apparente. Après vérification, il s’agissait d’un frais de dépannage suite à une panne mécanique sur leur véhicule. Ce frais est contractuellement à la charge du fournisseur, sauf en cas de force majeure. Nous avons donc contesté ce montant également.

Au total, les contrôles ont permis de sécuriser 234,00 € HT de dépense indue. Cette démarche proactive a renforcé notre position dans les négociations annuelles à venir. Elle a également permis de mettre à jour nos procédures de vérification pour inclure un contrôle systématique des frais annexes.

## Action préventive et mise en place de nouveaux contrôles

Pour prévenir la récurrence de ces erreurs, une action préventive a été définie et mise en œuvre immédiatement. La première mesure consiste à instaurer un contrôle croisé automatique entre les factures fournisseurs et les bons de livraison réceptifs. Ce contrôle sera effectué par notre logiciel de gestion avant la validation des paiements. Si une ligne de transport apparaît sur une facture sans correspondance avec un BL de sortie ou de réception, le système bloquera le paiement et alertera le contrôle de gestion. Cette fonctionnalité est en cours de paramétrage et sera opérationnelle à partir du 15 janvier 2027.

La deuxième mesure est organisationnelle. Les équipes de Rezé et de Cesson doivent désormais photographier les bons de livraison au moment de la réception et les joindre au dossier comptable. Cette preuve numérique permettra de accélérer les vérifications futures. De plus, une réunion de formation a été planifiée pour le 18 décembre pour sensibiliser les équipes administratives aux nouveaux codes de frais et aux pièges courants liés aux regroupements de lignes. Cette formation durera une heure et se déroulera dans la salle de réunion du centre de Rezé. Elle est obligatoire pour tout le personnel concerné par la facturation.

## Échéances et suivi de la régularisation

La régularisation du compte Océanide est attendue sur le relevé de décembre. J’ai envoyé une mise en demeure le 6 décembre, leur demandant d’émettre un avoir pour 100,80 € TTC. Leur service commercial a confirmé la réception de nos preuves et a accepté l’annulation de la ligne de transport dupliquée. L’avoir est en cours de production par leur service comptable. Il est prévu que cet avoir nous parvienne avant le 20 décembre. Nous procéderons à l’imputation de cet avoir sur la prochaine facture ou à un remboursement direct, selon leur choix.

Le suivi de cette régularisation est confié à l’équipe administrative de Rezé. Ils devront vérifier que l’avoir est bien enregistré dans notre ERP et que le solde du compte fournisseur est ramené à zéro. Si l’avoir n’est pas reçu avant le 20 décembre, je relancerai personnellement leur direction. Cette affaire illustre la nécessité d’une vigilance constante sur les coûts logistiques, qui représentent une part non négligeable de nos charges opérationnelles. La précision dans la gestion de ces flux est essentielle pour maintenir notre compétitivité et la rentabilité de nos deux centres de lavage.

Le dossier de litige est maintenant clôturé sur le plan factuel. Les preuves sont archivées dans le serveur interne sous le répertoire « Litiges 2026 Océanide ». Les corrections paramétriques de l’ERP ont été validées par le service informatique et testées sur des cas fictifs. La prochaine revue de compte aura lieu le 5 janvier pour s’assurer que la nouvelle procédure de contrôle croisé fonctionne correctement. Les équipes de terrain ont confirmé leur accord sur la nouvelle procédure de photographier les bons de livraison.

Cette mise en place collective permettra de sécuriser nos flux financiers et de garantir la fiabilité de notre reporting mensuel. La correction du doublon de transport de la facture OC-614 est donc en cours de finalisation comptable.
