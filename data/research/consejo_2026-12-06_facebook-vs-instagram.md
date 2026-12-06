# Consejo — ¿Facebook e Instagram con planes distintos? (06/12/2026)

## Pregunta
¿Separar Facebook e Instagram? Propuesta: 1) desactivar ya el compartido automático de Facebook a
Instagram; 2) en Instagram solo reels y carruseles; 3) en 7 días, decidir un horario propio para Instagram.
Prioridades después: 3 ganchos por reel, filtro de tema repetido en 24 h, comentarios.

Datos (29/11 → 06/12):
- **Facebook:** 4.295 de alcance, 7.136 vistas, 199 interacciones, 23 seguidores. 87 reels, media de
  47 vistas, 3,8 s de retención, 0 compartidos.
- **Instagram:** 8.120 de alcance, 10.692 vistas, 218 interacciones, 8 seguidores, 18 visitas al perfil.
  Los mejores reels tienen 138-156 vistas; 0 compartidos y 0 guardados. Las imágenes fijas tienen 0 vistas.
  Hay repetidos (Ninja ×2, Messi ×2).
- Lo que se juega la página: la invitación de monetización de **Facebook** y el crecimiento real.

## Contraria
Separar las redes duplica el trabajo y el riesgo, con una sola semana de datos. El alcance de Instagram
está inflado por los repetidos y por el empujón que Instagram da a las cuentas nuevas. De 8.120 cuentas
alcanzadas solo 18 visitaron el perfil (0,2 %): la gente ve y no sigue. Y lo más peligroso: hoy el bot
falló al subir a Instagram con el error 403 "Application request limit reached", y aun así la publicación
apareció, seguramente por el compartido automático. **Si se desactiva ese compartido sin arreglar antes
el 403, Instagram puede quedarse sin publicaciones.**

## Primeros principios
El problema no es en qué red publicar: es que nadie se queda ni comparte. Hay 3,8 s de retención en
Facebook, y 0 compartidos y 0 guardados en las dos redes. Separar los planes no arregla eso; un buen gancho
en los 3 primeros segundos lo arregla en las dos a la vez. Además, la meta declarada es la monetización de
**Facebook**. Instagram sirve para descubrimiento y para la marca, pero el dinero se decide en Facebook.
Primero la retención; luego el reparto entre redes.

## Expansiva
Instagram le está enseñando tus reels a gente que no te sigue, con el doble de alcance que Facebook. Ese
es el motor de descubrimiento que Facebook no te está dando. Oportunidades baratas:
- fijar en el perfil los 3 mejores reels;
- una biografía clara ("Noticias gaming en 20 s, todos los días");
- carruseles de "lo más importante de la semana", que son lo que más se guarda;
- más adelante, reels de prueba solo para no seguidores, si la API lo permite.

Las 18 visitas al perfil son la fuga: hay que convertirlas en seguidores.

## Forastera
Un desconocido entra a @r4dargamer y ve la misma noticia de Ninja dos veces, la de Messi dos veces, imágenes
con 0 vistas y todas las portadas con la misma plantilla verde. Parece una cuenta automática de spam, y no
la sigue. Antes de un plan distinto, Instagram necesita un perfil limpio: sin repetidos, sin imágenes
muertas y con portadas que se distingan entre sí.

## Ejecutora
Mañana, gratis y con lo que ya existe:
1. Revisar en las ejecuciones de hoy y mañana si el bot ya publica en Instagram sin el 403 con el token
   nuevo. **Solo entonces** desactivar el compartido automático.
2. Añadir a `config.yaml` una opción para que en Instagram solo salgan reels y carruseles.
3. Borrar el Ninja repetido con el botón "Borrar publicación" (sirve de prueba del permiso de borrado).
4. Empezar con los 3 ganchos por reel.

Medir en 7 días: alcance medio por reel en Instagram, seguidores nuevos y visitas al perfil.

## Veredicto
- **Coinciden:** el cuello de botella es la retención y los compartidos, no la red. Separar por formato
  es barato y sensato; un plan de Instagram completamente propio es prematuro.
- **Chocan:** la mirada expansiva quiere invertir en Instagram, que es donde está el alcance; la de primeros
  principios recuerda que la monetización es en Facebook.
- **Punto ciego:** el **error 403 al publicar en Instagram**. Puede que hoy sea el compartido automático el
  que está salvando Instagram. El orden importa: primero comprobar que el bot publica bien con el token
  nuevo y después desactivar el compartido.
- **Recomendación:** separación **ligera**. Mismo horario; en Instagram solo reels y carruseles; perfil
  limpio. El plan propio de Instagram se decide el 13/12 con datos limpios.
  Prioridades: 1) 3 ganchos por reel; 2) solo reels y carruseles en Instagram + no repetir tema en 24 h;
  3) comprobar comentarios y el 403.
- **Primer paso:** opción `publicacion.instagram_formatos: ["reel", "carrusel"]` en `config.yaml` (con un
  pequeño cambio en `bot/main.py`). Medir en 7 días el alcance por reel en Instagram, los seguidores nuevos
  y cuántas veces sale el 403 en los registros.
