import cv2
import numpy as np
import asyncio
import logging
import threading
import time
from queue import Queue
from unitree_webrtc_connect.webrtc_driver import UnitreeWebRTCConnection, WebRTCConnectionMethod
from aiortc import MediaStreamTrack

# Configuration des logs
logging.basicConfig(level=logging.WARNING)

def main():
    frame_queue = Queue()

    # --- CONFIGURATION ---
    # Remplacez les X par votre numéro de série (situé sous le robot ou dans l'app)
    SERIAL_NUMBER = "B42D2000P7IC738A" 
    
    # Connexion en mode LocalSTA (Via iPhone/Routeur)
    conn = UnitreeWebRTCConnection(WebRTCConnectionMethod.LocalSTA, serialNumber=SERIAL_NUMBER)
    # ---------------------

    async def recv_camera_stream(track: MediaStreamTrack):
        """Réception du flux vidéo"""
        while True:
            frame = await track.recv()
            img = frame.to_ndarray(format="bgr24")
            frame_queue.put(img)

    def run_asyncio_loop(loop):
        """Gestion de la boucle réseau dans un thread séparé"""
        asyncio.set_event_loop(loop)
        loop.run_until_complete(setup())
        loop.run_forever()

    async def setup():
        """Séquence principale : Connexion -> Mouvement -> Caméra"""
        try:
            print(f"[1/5] Recherche du robot {SERIAL_NUMBER}...")
            await conn.connect()
            print("[2/5] Connecté ! Initialisation du mouvement...")

            # --- SÉQUENCE DE MOUVEMENT (Avancer de 1m) ---
            
            # 1. Se mettre debout (BalanceStand)
            print("-> Le robot se lève...")
            conn.motion.BalanceStand()
            await asyncio.sleep(2) # Pause pour la stabilisation

            # 2. Avancer (Vitesse 0.5 m/s * 2.0 sec = 1.0 mètre)
            print("-> Avance de 1 mètre...")
            vitesse_x = 0.5  # m/s
            duree = 2.0      # secondes
            
            start_time = time.time()
            while time.time() - start_time < duree:
                # On envoie la commande en boucle pour ne pas timeout
                conn.motion.Move(vitesse_x, 0.0, 0.0) 
                await asyncio.sleep(0.1) # Petit délai entre chaque envoi

            # 3. Arrêt complet
            print("-> Arrêt du mouvement.")
            conn.motion.Move(0.0, 0.0, 0.0)
            
            # ---------------------------------------------

            print("[3/5] Activation de la caméra...")
            conn.video.switchVideoChannel(True)
            conn.video.add_track_callback(recv_camera_stream)
            print("[4/5] Flux vidéo actif !")

        except Exception as e:
            print(f"ERREUR CRITIQUE : {e}")

    # Lancement du thread de communication
    loop = asyncio.new_event_loop()
    threading.Thread(target=run_asyncio_loop, args=(loop,), daemon=True).start()

    print("[5/5] Fenêtre vidéo ouverte. Appuyez sur 'q' pour quitter.")
    
    # Boucle d'affichage vidéo (Main Thread)
    while True:
        if not frame_queue.empty():
            img = frame_queue.get()
            cv2.imshow('Unitree Go2 - Vue Robot', img)
            
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
        else:
            time.sleep(0.01)
    
    cv2.destroyAllWindows()
    # Note: Pour arrêter proprement le thread async, il faudrait ajouter une logique de cleanup ici,
    # mais pour un script simple, fermer la fenêtre suffit.

if __name__ == "__main__":
    main()