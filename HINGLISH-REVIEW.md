# Hinglish lines for review

Every text the player can see when they choose Hinglish. These are drafts: **none of them is in the game yet**.

How to review:

- Change the **Hinglish** column directly. The Notes column is free for your comments.
- Leave the ID and English columns as they are, and keep `{place}`, `%s` and similar pieces.
- `<br>` is a new line. `·` at the start or end of a text is a space that matters.
- Names of people and places stay in English. Text in single quotes, like 'look around', is what the terminal game accepts, so it stays in English too.

**New: 55 topic lines**, marked "new" in the Notes column, at the end of each character's table. In Hinglish a character answers with one of these when the player mentions that topic.

Choices used throughout, which you can overrule once for all lines:

- Everyone says **aap** to the player, and buttons use the **-ein** form ("Band karein").
- Mara speaks as a woman ("rahi hoon"), Sami and Orin as men ("raha hoon"). Voss is always "woh ... the / hain".
- Common English words stay: clinic, storm, signal, door, key ring, notebook, hint.


## Story, places and clues

| ID | English | Hinglish | Notes |
| --- | --- | --- | --- |
| `objective` | Find Dr. Elian Voss, the scientist who vanished from the town. | Dr. Elian Voss ko dhoondhiye, woh scientist jo town se gayab ho gaye hain. |  |
| `opening` | A storm has passed over the small town of Lumen. Dr. Elian Voss is missing, and the townspeople disagree about when anyone last saw the scientist. You begin in the Town Square. | Lumen ke chhote se town se ek storm guzra hai. Dr. Elian Voss missing hain, aur town ke log is baat par ek raay nahi hain ki unhe last time kisne aur kab dekha. Aap Town Square se shuru karte hain. |  |
| `place.town_square` | A rain-darkened square surrounded by shuttered shops. | Baarish se bheega hua andhera square, chaaron taraf band dukaanein. |  |
| `clue.square_notice` | A damp notice says Dr. Voss was expected at the clinic after dusk. | Ek bheega hua notice kehta hai ki Dr. Voss shaam dhalne ke baad clinic aane wale the. |  |
| `spot.square_notice` | Notice board | Notice board |  |
| `place.clinic` | A modest clinic with a generator humming in the back room. | Ek chhota sa clinic, jiske back room mein generator ki awaaz aa rahi hai. |  |
| `clue.clinic_log` | The visitor log has a torn page covering the hour Dr. Voss arrived. | Visitor log ka ek page phata hua hai, theek us ghante ka jab Dr. Voss aaye the. |  |
| `spot.clinic_log` | Visitor log | Visitor log |  |
| `place.observatory` | A small observatory overlooking the roofs of Lumen. | Ek chhoti si observatory, jahan se Lumen ki chhatein dikhti hain. |  |
| `clue.observatory_signal` | A receiver has recorded a brief signal from beyond the town limits. | Receiver ne town ki had ke bahar se aaya ek chhota sa signal record kiya hai. |  |
| `spot.observatory_signal` | Receiver | Receiver |  |
| `clue.belled_key_ring` | A key ring with a small brass bell hangs by the door. | Door ke paas ek key ring latki hai, jisme peetal ki chhoti si ghanti lagi hai. |  |
| `spot.belled_key_ring` | Key ring by the door | Door ke paas key ring | No ghanti here: the bell is for the player to notice. |
| `place.relay_station` | An abandoned relay station on the ridge north of town, half-buried in storm debris. | Town ke north mein ridge par ek khaali padi relay station, storm ke malbe mein aadhi dabi hui. |  |
| `locked.relay_station` | You don't know of any way out of town in that direction. | Us taraf town se bahar jaane ka koi raasta aapko nahi pata. |  |

## Mara Vale (female)

| ID | English | Hinglish | Notes |
| --- | --- | --- | --- |
| `mara.statement` | Dr. Voss kept asking me about strange readings outside Lumen. I thought it was just his work. | Dr. Voss mujhse baar baar Lumen ke bahar ki ajeeb readings ke baare mein poochhte the. Mujhe laga yeh bas unka kaam hai. |  |
| `mara.line1` | Half the town lost power in that storm. I've been checking on people since dawn. | Us storm mein aadhe town ki bijli chali gayi. Main subah se logon ka haal dekh rahi hoon. |  |
| `mara.line2` | If you find something, tell me. I can't organize a search on rumours. | Kuch mile to mujhe bataiye. Main afwaahon par search shuru nahi kar sakti. |  |
| `mara.line3` | Sami's been on edge, but he's been on shift for two days straight. | Sami thoda pareshan hai, lekin woh do din se lagataar shift par hai. |  |
| `mara.line4` | Dr. Voss wasn't one for small talk. Always had his head in his readings. | Dr. Voss ko idhar udhar ki baatein pasand nahi thi. Hamesha apni readings mein khoye rehte the. |  |
| `mara.line5` | Facts first. Then we decide what to do. | Pehle facts. Phir decide karenge kya karna hai. |  |
| `mara.line6` | I don't trade in gossip. Bring me something solid. | Main gossip nahi karti. Kuch pakka lekar aaiye. |  |
| `mara.line7` | Voss kept odd hours. Nobody thought much of it. | Voss ke aane jaane ka koi time nahi tha. Kisi ne zyada dhyan nahi diya. |  |
| `mara.unsure1` | I only deal in what I've seen. | Main sirf wahi batati hoon jo maine dekha hai. | Said when an AI line is blocked (all "unsure" lines). |
| `mara.unsure2` | Can't help you there. I didn't see it. | Isme main help nahi kar sakti. Maine nahi dekha. |  |
| `mara.unsure3` | That's not something I know, and I won't guess. | Yeh mujhe nahi pata, aur main andaaza nahi lagaungi. |  |
| `beat.mara_deduction` | Beyond the limits, to the north? There's only one thing out there. The old relay station on the ridge. | Town ki had ke bahar, north ki taraf? Wahan sirf ek hi cheez hai. Ridge par purani relay station. | "north" and "ridge" kept in English. |
| `mara.accusation1` | I've told you what I saw. Check it. | Jo maine dekha, wahi bataya. Check kar lijiye. | new: accusations |
| `mara.accusation2` | Ask me straight and I'll answer straight. | Seedha poochhiye, seedha jawab dungi. | new: accusations |
| `mara.accusation3` | I don't point fingers without proof. Neither should you. | Bina proof ke main kisi par ungli nahi uthati. Aap bhi mat uthaiye. | new: accusations |
| `mara.voss1` | Dr. Voss asked me about those readings more than once. He never said why. | Dr. Voss ne mujhse un readings ke baare mein ek se zyada baar poochha. Wajah kabhi nahi batayi. | new: Dr. Voss |
| `mara.voss2` | I didn't see him that night. Start with the people who did. | Us raat maine unhe nahi dekha. Pehle unse poochhiye jinhone dekha tha. | new: Dr. Voss |
| `mara.voss3` | He kept his work to himself. I didn't push him on it. | Apna kaam woh apne tak hi rakhte the. Maine zor nahi diya. | new: Dr. Voss |
| `mara.storm1` | Bad storm. Shops shut, lights out. People first, repairs after. | Bura storm tha. Dukaanein band, light band. Pehle log, phir repair. | new: the storm |
| `mara.storm2` | I've been going door to door since the storm. People need checking on. | Storm ke baad se main ghar ghar jaa rahi hoon. Logon ka haal dekhna zaroori hai. | new: the storm |
| `mara.night1` | That night I was seeing to the town. I didn't see what happened at the clinic. | Us raat main town sambhal rahi thi. Clinic mein kya hua, maine nahi dekha. | new: the night |
| `mara.night2` | Check the times. Who was where, and when. | Time check kijiye. Kaun kahan tha, aur kab. | new: the night |
| `mara.job1` | I'm the town coordinator. When something goes wrong in Lumen, I get people organized. | Main town coordinator hoon. Lumen mein kuch gadbad ho to logon ko main organize karti hoon. | new: their job |
| `mara.job2` | I look after the town. Right now that means checking on everyone. | Main town ka dhyan rakhti hoon. Abhi iska matlab hai sabka haal dekhna. | new: their job |
| `mara.thanks1` | No need. Just bring me facts. | Iski zaroorat nahi. Bas mujhe facts la dijiye. | new: thanks |
| `mara.thanks2` | That's what I'm here for. | Main isi ke liye yahan hoon. | new: thanks |
| `mara.greeting1` | Hello. What do you need to know? | Namaste. Aapko kya jaanna hai? | new: greetings |
| `mara.greeting2` | Tired, but on my feet. What have you found? | Thaki hui hoon, par kaam chal raha hai. Aapko kya mila? | new: greetings |

## Sami Reed (male)

| ID | English | Hinglish | Notes |
| --- | --- | --- | --- |
| `sami.statement` | I already told everyone. I don't remember him leaving. | Main sabko pehle hi bata chuka hoon. Mujhe unka jaana yaad nahi hai. |  |
| `sami.line1` | Why does everyone keep asking me? | Sab log baar baar mujhse hi kyun poochhte hain? |  |
| `sami.line2` | Sorry, I... the equipment's been acting up since the storm. | Sorry, main... storm ke baad se equipment theek se kaam nahi kar raha. |  |
| `sami.line3` | He came in at dusk. I remember that much. After that, the lights went. | Woh shaam ko aaye the. Itna mujhe yaad hai. Uske baad light chali gayi. |  |
| `sami.line4` | I didn't do anything to him. I just didn't see. | Maine unke saath kuch nahi kiya. Maine bas dekha nahi. |  |
| `sami.line5` | Can we talk later? I need to check the back room. | Kya hum baad mein baat karein? Mujhe back room check karna hai. |  |
| `sami.line6` | I've fixed that monitor three times today. It keeps flickering. Like everything else around here, I guess. | Maine woh monitor aaj teen baar theek kiya hai. Phir bhi flicker karta rehta hai. Yahan sab kuch aisa hi hai, shayad. |  |
| `sami.line7` | People keep looking at me like I did something. I just work here. I fix things. That's all I do. | Log mujhe aise dekhte hain jaise maine kuch kiya ho. Main bas yahan kaam karta hoon. Cheezein theek karta hoon. Bas itna hi. |  |
| `sami.line8` | Sorry, I keep looking at the back room. It's a habit. Don't read anything into it. | Sorry, main baar baar back room ki taraf dekhta hoon. Aadat hai. Iska koi matlab mat nikaaliye. |  |
| `sami.unsure1` | I... I don't know. I was in the back room. | Mujhe... mujhe nahi pata. Main back room mein tha. |  |
| `sami.unsure2` | I'm not sure. Sorry. It was dark, and I was busy with the equipment. | Pakka nahi keh sakta. Sorry. Andhera tha, aur main equipment mein busy tha. |  |
| `sami.unsure3` | I really can't say. I wish I could, I... sorry. | Main sach mein nahi bata sakta. Kaash bata paata, main... sorry. |  |
| `sami.reaction1` | I didn't tear anything. I swear. | Maine kuch nahi phaada. Kasam se. |  |
| `beat.sami_confession` | The generator. I forgot to fill it. If the lights had been on, maybe someone would have seen what happened to him. I was in the back room the whole time. But I heard the front door. And a little bell, like keys. | Generator. Main usme fuel bharna bhool gaya tha. Agar light hoti, to shayad koi dekh leta ki unke saath kya hua. Main poore time back room mein tha. Lekin maine front door ki awaaz suni thi. Aur ek chhoti si ghanti, jaise chaabiyon ki. | Bell clue: he only says what he heard. |
| `sami.accusation1` | I'm not lying. I know how it looks, but I'm not. | Main jhooth nahi bol raha. Jaanta hoon kaisa lagta hai, par nahi bol raha. | new: accusations |
| `sami.accusation2` | Please don't say it like that. I'd never hurt him. | Please, aise mat boliye. Main unhe kabhi nuksaan nahi pahunchaunga. | new: accusations |
| `sami.accusation3` | Ask me calmly, please. I can't think when people push. | Please, aaram se poochhiye. Log dabaav daalte hain to main soch nahi paata. | new: accusations |
| `sami.bell1` | A small bell, like keys. Near the front door. That's all I heard. | Ek chhoti si ghanti, jaise chaabiyon ki. Front door ke paas. Bas itna hi suna. | new: the bell, after his confession |
| `sami.bell2` | I don't know whose bell it was. I only heard it. I didn't see anyone. | Mujhe nahi pata woh ghanti kiski thi. Maine sirf suni thi. Kisi ko dekha nahi. | new: the bell, after his confession |
| `sami.bell3` | I keep thinking about that little bell. I wish I'd gone to look. | Main baar baar us chhoti si ghanti ke baare mein sochta hoon. Kaash main dekhne gaya hota. | new: the bell, after his confession |
| `sami.voss1` | He signed the visitor log, like everyone does. I... that's what I remember. | Unhone visitor log mein sign kiya, jaise sab karte hain. Mujhe... mujhe itna yaad hai. | new: Dr. Voss |
| `sami.voss2` | He came at dusk. I didn't see him leave. I'm sorry, I really didn't. | Woh shaam ko aaye the. Unhe jaate hue maine nahi dekha. Sorry, sach mein nahi dekha. | new: Dr. Voss |
| `sami.voss3` | I hope he's all right. I think about it, and then I, um... check the equipment again. | Umeed hai woh theek honge. Main yahi sochta hoon, phir... equipment dobara check karne lagta hoon. | new: Dr. Voss |
| `sami.storm1` | The storm cut the power. The equipment hates that. Sorry, I'm rambling. | Storm se power chali gayi thi. Equipment ke liye yeh bura hota hai. Sorry, main bas bolta ja raha hoon. | new: the storm |
| `sami.storm2` | I don't like storms. First everything flickers, then everyone wants answers. | Mujhe storm pasand nahi. Pehle sab kuch flicker karta hai, phir sabko jawab chahiye hote hain. | new: the storm |
| `sami.night1` | When the lights went, I was in the back room with the generator. I mean... that's where I was. | Jab light gayi, main back room mein tha, generator ke paas. Matlab... main wahin tha. | new: the night |
| `sami.night2` | It was dark. I spent the whole blackout in the back room. | Andhera tha. Poore blackout mein main back room mein hi raha. | new: the night |
| `sami.job1` | I look after the clinic's equipment. If something breaks, I fix it. Usually. | Main clinic ka equipment sambhalta hoon. Kuch kharab ho to theek karta hoon. Aam taur par. | new: their job |
| `sami.job2` | I'm just the technician. Machines are easier than people, honestly. | Main bas technician hoon. Sach kahun to machines logon se aasaan hoti hain. | new: their job |
| `sami.thanks1` | Oh. Um, sure. Thank you for asking nicely. | Oh. Ji, koi baat nahi. Aaram se poochhne ke liye thanks. | new: thanks |
| `sami.thanks2` | It's okay. I should get back to the equipment. | Koi baat nahi. Mujhe equipment ke paas wapas jaana chahiye. | new: thanks |
| `sami.greeting1` | Oh, hello. Sorry, you startled me. | Oh, namaste. Sorry, main chaunk gaya. | new: greetings |
| `sami.greeting2` | I'm fine. Just tired. It's been two days. | Main theek hoon. Bas thak gaya hoon. Do din ho gaye hain. | new: greetings |

## Orin Bell (male)

| ID | English | Hinglish | Notes |
| --- | --- | --- | --- |
| `orin.statement` | A signal came in around the time he vanished. The source is unclear, I'm afraid. | Jis time woh gayab hue, lagbhag usi time ek signal aaya tha. Uska source saaf nahi hai, maaf kijiye. | His cover story ("unclear"). |
| `orin.line1` | Poor Sami. He's been so shaken since the storm. | Bechara Sami. Storm ke baad se woh bahut ghabraya hua hai. |  |
| `orin.line2` | Storms do strange things to the receiver. Most of what it hears is noise. | Storm mein receiver ajeeb cheezein pakadta hai. Zyada tar to bas noise hota hai. |  |
| `orin.line3` | Elian loved a mystery. I hope he's just sheltering somewhere. | Elian ko mystery bahut pasand thi. Umeed hai woh kahin aaraam se ruke honge. |  |
| `orin.line4` | Have you spoken to Sami? He was at the clinic all night. | Kya aapne Sami se baat ki? Woh poori raat clinic mein tha. |  |
| `orin.line5` | I'd help more if I could. The data simply isn't clear. | Ho sakta to main aur help karta. Data hi saaf nahi hai. |  |
| `orin.line6` | Do sit, if you like. It's a cold night to be out asking questions. | Chahein to baith jaiye. Itni thandi raat mein sawaal poochhte phirna aasaan nahi. |  |
| `orin.line7` | I'm sure there's a sensible explanation. There usually is. | Iski koi seedhi si wajah zaroor hogi. Aksar hoti hai. |  |
| `orin.line8` | The storm took out the road lights. I do hope everyone got home safely. | Storm ne road ki lights band kar di. Umeed hai sab log theek se ghar pahunch gaye honge. |  |
| `orin.unsure1` | I'm afraid I can't help with that. | Maaf kijiye, isme main aapki help nahi kar sakta. |  |
| `orin.unsure2` | That's rather outside what I know, I'm sorry. | Yeh meri jaankari se bahar hai, maaf kijiye. |  |
| `orin.unsure3` | I wish I could tell you more. I'm afraid I can't. | Kaash main aapko aur bata paata. Afsos, nahi bata sakta. |  |
| `orin.deflect1` | I'm not sure what you're getting at. I've told you what I know. | Main samjha nahi aap kya kehna chahte hain. Jo mujhe pata tha, main bata chuka hoon. |  |
| `orin.deflect2` | (quieter) That's... a coincidence. A lot of things happened that night. | (dheemi awaaz mein) Yeh... ek ittefaq hai. Us raat bahut kuch hua tha. |  |
| `beat.orin_confession` | I left him there. He made me promise. The path flooded, and I told myself I'd go back in the morning. I never did. | Main unhe wahan chhod aaya. Unhone mujhse promise liya tha. Raaste mein paani bhar gaya, aur maine khud se kaha ki subah wapas jaunga. Main kabhi nahi gaya. |  |
| `orin.accusation1` | That's a heavy thing to say. I hope you're sure. | Yeh bahut badi baat hai. Umeed hai aap soch samajh kar keh rahe hain. | new: accusations |
| `orin.accusation2` | I understand you're worried. We all are. | Main samajhta hoon aap pareshan hain. Hum sab hain. | new: accusations |
| `orin.bell1` | How curious. I couldn't say what that might be. | Ajeeb baat hai. Main nahi bata sakta woh kya ho sakta hai. | new: the bell |
| `orin.bell2` | Is it important? Do sit down, it's cold outside. | Kya yeh zaroori hai? Baithiye na, bahar bahut thand hai. | new: the bell |
| `orin.signal1` | The source is unclear, I'm afraid. I wouldn't read too much into it. | Source saaf nahi hai, maaf kijiye. Main aapki jagah iska zyada matlab na nikaalta. | new: the signal |
| `orin.signal2` | It was a brief signal. After that, only noise. | Bahut chhota sa signal tha. Uske baad bas noise. | new: the signal |
| `orin.signal3` | I logged it, as I log everything. There isn't much more to tell. | Maine use likh liya tha, jaise sab kuch likhta hoon. Batane ko aur zyada kuch nahi hai. | new: the signal |
| `orin.voss1` | Elian was always chasing the next question. It's like him to lose track of time. | Elian hamesha agle sawaal ke peechhe rehte the. Time ka dhyan na rehna unki purani aadat hai. | new: Dr. Voss |
| `orin.voss2` | A remarkable mind, Elian. I do hope he's keeping warm. | Elian ka dimaag kamaal ka hai. Umeed hai woh thand se bache honge. | new: Dr. Voss |
| `orin.voss3` | Perhaps Sami could tell you more. He was the one at the clinic. | Shayad Sami aapko zyada bata sake. Clinic mein to wahi tha. | new: Dr. Voss |
| `orin.storm1` | A dreadful storm. I've rarely known one so loud. | Bahut bhayanak storm tha. Itna shor maine kam hi suna hai. | new: the storm |
| `orin.storm2` | We have our own batteries here, so the storm troubled us less than most. | Yahan apni batteries hain, isliye storm se yahan auron se kam pareshani hui. | new: the storm |
| `orin.night1` | It was a confusing night for everyone. I'd rather not add to the rumours. | Woh raat sabke liye uljhan bhari thi. Main afwaahein badhana nahi chahta. | new: the night |
| `orin.night2` | I can't say much about that night, I'm sorry. Have you asked Sami? | Us raat ke baare mein zyada nahi bata sakta, maaf kijiye. Aapne Sami se poochha? | new: the night |
| `orin.job1` | I keep the observatory, and I catalog every signal it receives. Quiet work, mostly. | Main observatory sambhalta hoon, aur yahan aane wala har signal catalog karta hoon. Zyada tar shaant kaam hai. | new: their job |
| `orin.job2` | I listen to the sky and write down what I hear. It suits me. | Main aasmaan ko sunta hoon aur jo sunai de, likh leta hoon. Mujhe yahi pasand hai. | new: their job |
| `orin.thanks1` | Not at all. Do take care out there. | Koi baat nahi. Bahar apna khayal rakhiyega. | new: thanks |
| `orin.thanks2` | You're very kind. I'm always glad to talk. | Aap bahut achhe hain. Baat karke hamesha achha lagta hai. | new: thanks |
| `orin.greeting1` | Good evening. Do come in out of the cold. | Namaste. Andar aaiye, bahar thand hai. | new: greetings |
| `orin.greeting2` | I'm quite well, thank you. A little short of sleep. | Main theek hoon, shukriya. Bas neend thodi kam hui hai. | new: greetings |

## Hints

| ID | English | Hinglish | Notes |
| --- | --- | --- | --- |
| `hint.show_how1` | Found something? Talk to someone and show it to them with the Show button, or type: show \<person> \<item>. | Kuch mila? Kisi se baat kijiye aur Dikhayein button se use dikhaiye, ya type kijiye: show \<person> \<item>. |  |
| `hint.start1` | Someone in the square might have seen a notice. | Square mein shayad kisi ne koi notice dekha ho. |  |
| `hint.start2` | Try investigating where you stand. | Jahan aap khade hain, wahan jaanch karke dekhiye. |  |
| `hint.start3` | Investigate the Town Square. | Town Square ki jaanch kijiye. |  |
| `hint.no_suspect1` | Who was at the clinic when Voss arrived? | Jab Voss aaye, tab clinic mein kaun tha? |  |
| `hint.no_suspect2` | Sami seems nervous. Maybe give him a chance to talk. | Sami ghabraya hua lagta hai. Shayad use baat karne ka mauka dena chahiye. |  |
| `hint.no_suspect3` | Talk to Sami again, or show him the torn log. | Sami se phir baat kijiye, ya use phata hua log dikhaiye. |  |
| `hint.sami_stuck1` | Sami heard something that night. | Sami ne us raat kuch suna tha. |  |
| `hint.sami_stuck2` | A small bell. Where have you seen one? | Ek chhoti si ghanti. Aapne aisi ghanti kahan dekhi hai? |  |
| `hint.sami_stuck3` | Look around the Hilltop Observatory. | Hilltop Observatory mein aas paas dekhiye. |  |
| `hint.orin_slip1` | Who in Lumen records every signal? | Lumen mein har signal ka record kaun rakhta hai? |  |
| `hint.orin_slip2` | Orin catalogs every signal. Can the source really be unclear? | Orin har signal ka record rakhta hai. Kya source sach mein unclear ho sakta hai? |  |
| `hint.orin_slip3` | Confront Orin with the bell, the torn log and the signal. | Ghanti, phate hue log aur signal ke saath Orin ka saamna kijiye. |  |
| `hint.find_location1` | Mara knows Lumen better than anyone. | Lumen ko Mara se behtar koi nahi jaanta. |  |
| `hint.find_location2` | Tell Mara where the signal came from. | Mara ko bataiye ki signal kahan se aaya tha. |  |
| `hint.find_location3` | Tell Mara about the observatory signal. | Mara ko observatory signal ke baare mein bataiye. |  |

## Ending

| ID | English | Hinglish | Notes |
| --- | --- | --- | --- |
| `ending.arrival` | You climb the ridge past fallen cables. Inside the relay station, Dr. Voss sits against a rack of old equipment, his ankle wrapped in his scarf, a notebook full of readings on his lap. | Aap giri hui cables ke paas se ridge par chadhte hain. Relay station ke andar Dr. Voss purane equipment ke rack se tek lagaye baithe hain. Unka takhna unke scarf mein bandha hai, aur god mein readings se bhari notebook hai. |  |
| `ending.greeting` | Voss: "You found me. I was starting to think no one would come." | Voss: "Aapne mujhe dhoondh liya. Mujhe lagne laga tha ki koi nahi aayega." |  |
| `ending.path_a` | Orin: "I'm sorry, Elian. I should have come back." | Orin: "Mujhe maaf karna, Elian. Mujhe wapas aana chahiye tha." |  |
| `ending.path_b` | Voss: "Does Orin know you're here? He was only keeping his promise." | Voss: "Kya Orin ko pata hai ki aap yahan hain? Woh bas apna promise nibha raha tha." |  |
| `ending.notebook` | Voss, looking at his notebook: "The signal repeated twice more while I waited. It isn't from anywhere on Earth." | Voss, apni notebook dekhte hue: "Mere intezaar ke dauraan signal do baar aur aaya. Yeh Earth ki kisi jagah se nahi hai." |  |
| `ending.closing` | The townspeople help Dr. Voss back to Lumen. At the observatory, the receiver quietly picks up the signal again. | Town ke log Dr. Voss ko wapas Lumen le aate hain. Observatory mein receiver chupchaap phir se wahi signal pakadta hai. |  |
| `ending.solved` | Case solved: Dr. Elian Voss is found alive. | Case solved: Dr. Elian Voss zinda mil gaye. |  |
| `summary.title` | Case solved | Case solved |  |
| `summary.path_a` | Path A: you caught Orin's lie, and he told you where Voss was. | Path A: aapne Orin ka jhooth pakda, aur usne bataya ki Voss kahan hain. |  |
| `summary.path_b` | Path B: Mara's old maps led you to the relay station. | Path B: Mara ke purane maps aapko relay station tak le gaye. |  |
| `summary.evidence` | Evidence found: {found} of {total} | Saboot mile: {total} mein se {found} |  |
| `summary.actions` | Actions taken: {count} | Kitne actions liye: {count} |  |

## Notebook names

| ID | English | Hinglish | Notes |
| --- | --- | --- | --- |
| `item.square_notice` | Square notice | Square notice |  |
| `item.the.square_notice` | the square notice | square notice |  |
| `item.clinic_log` | Clinic log | Clinic log |  |
| `item.the.clinic_log` | the clinic log | clinic log | Used inside sentences. |
| `item.observatory_signal` | Observatory signal | Observatory signal |  |
| `item.the.observatory_signal` | the observatory signal | observatory signal |  |
| `item.belled_key_ring` | Belled key ring | Ghanti wali key ring |  |
| `item.the.belled_key_ring` | the belled key ring | ghanti wali key ring |  |
| `item.Mara Vale's statement` | Mara Vale's statement | Mara Vale ka bayaan |  |
| `item.Sami Reed's statement` | Sami Reed's statement | Sami Reed ka bayaan |  |
| `item.Orin Bell's statement` | Orin Bell's statement | Orin Bell ka bayaan |  |
| `item.Sami Reed's confession` | Sami Reed's confession | Sami Reed ka confession |  |
| `item.Orin Bell's confession` | Orin Bell's confession | Orin Bell ka confession |  |
| `item.Mara Vale's deduction` | Mara Vale's deduction | Mara Vale ka andaaza |  |

## Game messages

| ID | English | Hinglish | Notes |
| --- | --- | --- | --- |
| `msg.001` | Your previous game is kept as {name}. | Aapka pichhla game {name} naam se rakha gaya hai. |  |
| `msg.002` | {name} has nothing more to add. | {name} ke paas aur kuch kehne ko nahi hai. |  |
| `msg.003` | There is no direct route to {place} from {here}. | {here} se {place} tak koi seedha raasta nahi hai. |  |
| `msg.004` | {name} isn't here. {name} is at {place}. | {name} yahan nahi hai. {name} is waqt {place} mein hai. |  |
| `msg.005` | That action is not understood yet. Try moving, talking, looking, or investigating. | Yeh action samajh nahi aaya. Kahin jaakar, baat karke, dekhkar ya jaanch karke dekhiye. |  |
| `msg.006` | I couldn't interpret that request. Please clarify what you want to do. | Yeh baat samajh nahi aayi. Please bataiye aap kya karna chahte hain. |  |
| `msg.007` | There are no routes out of here. | Yahan se bahar koi raasta nahi hai. |  |
| `msg.008` | Go to {stops}. | Is tarah jaiye: {stops}. |  |
| `msg.009` | {name} should be at the {place}. | {name} {place} mein hone chahiye. |  |
| `msg.010` | You travel to {place}. | Aap {place} pahunchte hain. |  |
| `msg.011` | You told {name} about {item}. | Aapne {name} ko bataya: {item}. |  |
| `msg.012` | You confront {name} with {item}. | Aap {name} ka saamna karte hain. Saboot: {item}. |  |
| `msg.013` | Which do you mean: {names} or {last}? | Aapka matlab kaunsa hai: {names} ya {last}? |  |
| `msg.014` | You don't know anything about {item} yet. | Aapko abhi iske baare mein kuch nahi pata: {item}. |  |
| `msg.015` | There's nothing to do. | Karne ko kuch nahi hai. |  |
| `msg.016` | I couldn't resolve every part of that request. Please clarify what you want to do. | Is baat ka har hissa samajh nahi aaya. Please bataiye aap kya karna chahte hain. |  |
| `msg.017` | To reach the {place}, go to {stops}. | {place} pahunchne ke liye pehle yahan jaiye: {stops}. |  |
| `msg.018` | From here you can go to: {places}. | Yahan se aap ja sakte hain: {places}. |  |
| `msg.019` | You're already at {place}. | Aap pehle se hi {place} mein hain. |  |
| `msg.020` | There is no route from {here} to {place}. | {here} se {place} tak koi raasta nahi hai. |  |
| `msg.021` | Ask about one person at a time, for example 'where is {name}?' | Ek time par ek hi insaan ke baare mein poochhiye, jaise 'where is {name}?' |  |
| `msg.022` | Did you mean {name}? | Kya aapka matlab {name} tha? |  |
| `msg.023` | I couldn't identify a destination in that request. | Samajh nahi aaya ki aap kahan jaana chahte hain. |  |
| `msg.024` | I couldn't identify whom you want to speak with. | Samajh nahi aaya ki aap kisse baat karna chahte hain. |  |
| `msg.025` | I couldn't identify whom you want to confront. | Samajh nahi aaya ki aap kiska saamna karna chahte hain. |  |
| `msg.026` | There's nothing more to find here. | Yahan dhoondhne ko aur kuch nahi hai. |  |
| `msg.027` | You have already searched this location thoroughly. | Aap is jagah ki poori jaanch kar chuke hain. |  |
| `msg.028` | I couldn't identify whom you want to inform. | Samajh nahi aaya ki aap kisko batana chahte hain. |  |
| `msg.029` | That person is not at your current location. | Woh insaan is jagah par nahi hai. |  |
| `msg.030` | You do not know that information yet. | Yeh baat aapko abhi pata nahi hai. |  |
| `msg.031` | That information cannot be shared. | Yeh baat share nahi ki ja sakti. |  |
| `msg.032` | That person already knows this information. | Unhe yeh baat pehle se pata hai. |  |
| `msg.033` | You now know the way to the {place}, from {gates}. | Ab aapko {gates} se {place} jaane ka raasta pata hai. |  |
| `msg.034` | You confront {name}. | Aap {name} ka saamna karte hain. |  |
| `msg.035` | I couldn't resolve every part of that request. Please clarify the complete action sequence. | Is baat ka har hissa samajh nahi aaya. Please poore actions ek ke baad ek bataiye. |  |
| `msg.036` | , then· | , phir· |  |
| `msg.037` | I'm not sure who you mean. Name them, for example 'where is {name}?' | Samajh nahi aaya aap kiski baat kar rahe hain. Naam lijiye, jaise 'where is {name}?' |  |
| `msg.038` | {name} tells you where {missing} is: the {place}. | {name} batata hai ki {missing} kahan hain: {place}. | For a man (Sami, Orin). |
| `msg.038.f` | {name} tells you where {missing} is: the {place}. (female speaker) | {name} batati hai ki {missing} kahan hain: {place}. | For a woman (Mara). |
| `msg.039` | You haven't moved. | Aap kahin nahi gaye. |  |
| `msg.040` | ·or· | ·ya· |  |
| `msg.041` | You resume your search in {place}. | Aap apni talaash {place} se aage badhate hain. |  |
| `msg.042` | Locations:· | Jagahein:· |  |
| `msg.043` | Characters:· | Log:· |  |
| `msg.044` | Go to the {place} from {gates} to find {name}. | {name} ko dhoondhne ke liye {gates} se {place} jaiye. |  |
| `msg.045` | I'm not sure which person you mean: {names}? Please use the name. | Samajh nahi aaya aap kiski baat kar rahe hain: {names}? Please naam lijiye. |  |
| `msg.046` | I'm not sure which place you mean: {names}? Please use the name. | Samajh nahi aaya aap kis jagah ki baat kar rahe hain: {names}? Please naam lijiye. |  |
| `msg.047` | Name one destination, for example 'how do I get to North Clinic?' | Ek hi jagah ka naam lijiye, jaise 'how do I get to North Clinic?' |  |
| `msg.048` | I don't know which place you mean. Name it, for example 'how do I get to North Clinic?' | Samajh nahi aaya aap kis jagah ki baat kar rahe hain. Naam lijiye, jaise 'how do I get to North Clinic?' |  |
| `msg.049` | {name} is here at {place}. | {name} yahin {place} mein hai. |  |
| `msg.050` | {name} is at {place}. | {name} {place} mein hai. |  |
| `msg.051` | All right, nothing was done. | Theek hai, kuch nahi kiya gaya. |  |
| `msg.052` | That interpretation included an action you didn't ask for, so nothing was done. Please rephrase what you want to do. | Isme ek aisa action aa gaya jo aapne kaha nahi tha, isliye kuch nahi kiya gaya. Please dusre shabdon mein kahiye. |  |
| `msg.053` | I could identify only part of that request. What would you like me to do? | Is baat ka sirf ek hissa samajh aaya. Aap kya karna chahte hain? |  |
| `msg.054` | Type 'new game' to play again. | Dobara khelne ke liye 'new game' type kijiye. |  |
| `msg.055` | Case solved: Dr. Elian Voss is found alive. Type 'new game' to play again, or 'quit' to leave Lumen. | Case solved: Dr. Elian Voss zinda mil gaye. Dobara khelne ke liye 'new game' type kijiye, ya Lumen se jaane ke liye 'quit'. |  |
| `msg.056` | Nobody knows where Dr. Voss is — that's what you're here to find out. | Kisi ko nahi pata ki Dr. Voss kahan hain. Yahi pata lagane aap yahan aaye hain. |  |
| `msg.057` | I couldn't work out what you want to do. Try 'look around', 'talk to Mara', 'where is Sami?', or 'how do I get to the clinic?'. | Samajh nahi aaya aap kya karna chahte hain. Aise likhkar dekhiye: 'look around', 'talk to Mara', 'where is Sami?', ya 'how do I get to the clinic?'. |  |
| `msg.058` | Nothing was shared. Information is shared only on a clear request, such as 'tell Mara about the notice'. | Kuch share nahi kiya gaya. Baat tabhi share hoti hai jab aap saaf kahein, jaise 'tell Mara about the notice'. |  |
| `msg.059` | That sounds like a question, so nothing was done. To act, say it directly, for example 'investigate' or 'go to the clinic'. | Yeh sawaal jaisa laga, isliye kuch nahi kiya gaya. Kuch karne ke liye seedha likhiye, jaise 'investigate' ya 'go to the clinic'. |  |
| `msg.060` | I read a negation in that request, so I haven't taken any action. Please rephrase what you want to do. | Is baat mein 'nahi' ya 'mat' jaisa kuch tha, isliye koi action nahi liya gaya. Please bataiye aap kya karna chahte hain. |  |
| `msg.061` | Try actions such as 'look around', 'go to the clinic', 'talk to Mara', or 'investigate'.<br>Ask for directions with 'how do I get to the observatory?', or 'where is everyone?'.<br>Speak to someone directly, like 'Sami, what did you hear?'. Type 'hint' if you're stuck.<br>Type 'new game' to start again; your current save is kept as a backup.<br>Type 'help' for these examples, 'cancel' to drop a question, or 'quit' (or 'q') to save and exit. | 'look around', 'go to the clinic', 'talk to Mara' ya 'investigate' jaise actions likhiye.<br>Raasta poochhne ke liye likhiye 'how do I get to the observatory?', ya 'where is everyone?'.<br>Kisi se seedha baat kijiye, jaise 'Sami, what did you hear?'. Atak jaayein to 'hint' type kijiye.<br>Phir se shuru karne ke liye 'new game' type kijiye; aapka current save backup mein rahega.<br>Yeh examples dekhne ke liye 'help', sawaal chhodne ke liye 'cancel', ya save karke band karne ke liye 'quit' (ya 'q') type kijiye. |  |
| `msg.062` | Clarification cancelled; no world state was changed. | Sawaal cancel kar diya gaya; game mein kuch nahi badla. |  |
| `msg.063` | There's nothing to cancel. | Cancel karne ko kuch nahi hai. |  |
| `msg.064` | I still couldn't work out that request, so I've dropped it. No world state was changed. | Yeh baat ab bhi samajh nahi aayi, isliye chhod di gayi. Game mein kuch nahi badla. |  |
| `msg.065` | Hint:· | Hint:· |  |
| `msg.066` | Start a new game? Your current save will be kept as a backup. (yes/no) | Naya game shuru karein? Aapka current save backup mein rahega. (yes/no) |  |
| `msg.067` | All right, your current game continues. | Theek hai, aapka current game jaari hai. |  |
| `msg.068` | If asked to clarify an action, answer with the missing place or person, or type 'cancel'. | Agar game kuch poochhe, to jagah ya insaan ka naam likhiye, ya 'cancel' type kijiye. |  |
| `msg.069` | There's nothing left to find. The case is solved. | Dhoondhne ko ab kuch nahi bacha. Case solved hai. |  |
| `msg.070` | Game saved. You can close the game window. | Game save ho gaya. Ab aap game window band kar sakte hain. |  |

## Menus, buttons and error screens

| ID | English | Hinglish | Notes |
| --- | --- | --- | --- |
| `label.001` | Continue | Continue karein |  |
| `label.002` | New Game | Naya Game |  |
| `label.003` | New game | Naya game |  |
| `label.004` | Settings | Settings |  |
| `label.005` | Quit | Game band karein |  |
| `label.006` | Back | Wapas |  |
| `label.007` | Yes | Haan |  |
| `label.008` | No | Nahi |  |
| `label.009` | Language: %s | Bhasha: %s |  |
| `label.010` | Brightness | Brightness |  |
| `label.011` | Volume | Volume |  |
| `label.012` | Reduce flashing | Flashing kam karein |  |
| `label.013` | Show touch controls | Touch controls dikhayein |  |
| `label.014` | Check for updates | Updates check karein |  |
| `label.015` | Version %s is available. | Version %s aa gaya hai. |  |
| `label.016` | Download | Download |  |
| `label.017` | Paused | Game ruka hua hai |  |
| `label.018` | Resume | Wapas khelein |  |
| `label.019` | Start over? Your save is kept. | Phir se shuru karein? Aapka save rahega. |  |
| `label.020` | Story | Kahani |  |
| `label.021` | Notebook (N) | Notebook (N) |  |
| `label.022` | Hint (H) | Hint (H) |  |
| `label.023` | Menu (Esc) | Menu (Esc) |  |
| `label.024` | Interact | Use karein |  |
| `label.025` | E: Talk to | E: Baat karein: |  |
| `label.026` | Close (Esc) | Band karein (Esc) |  |
| `label.027` | Close | Band karein |  |
| `label.028` | Begin | Shuru karein |  |
| `label.029` | Enter, Space, E or Esc | Enter, Space, E ya Esc |  |
| `label.030` | You: | Aap: |  |
| `label.031` | thinking | soch raha hai | For a man (Sami, Orin). |
| `label.031.f` | thinking (female speaker) | soch rahi hai | For a woman (Mara). |
| `label.032` | Type what you say, then press Enter | Jo kehna hai type kijiye, phir Enter dabaiye |  |
| `label.033` | Say | Bolein |  |
| `label.034` | Show ▾ | Dikhayein ▾ |  |
| `label.035` | To present evidence, use Show. | Saboot dikhane ke liye Dikhayein button use kijiye. |  |
| `label.036` | [You show: %s] | [Aap dikhate hain: %s] |  |
| `label.037` | Notebook | Notebook |  |
| `label.038` | Clues | Clues |  |
| `label.039` | Statements | Bayaan |  |
| `label.040` | Nothing yet. | Abhi kuch nahi. |  |
| `label.041` | new | naya |  |
| `label.042` | Close (N) | Band karein (N) |  |
| `label.043` | Play again | Phir se khelein |  |
| `label.044` | Back to title | Title par wapas |  |
| `label.045` | Sounds | Sounds |  |
| `label.047` | local AI off | local AI band hai |  |
| `label.048` | Not connected | Connect nahi hua |  |
| `label.049` | Starting… | Shuru ho raha hai… |  |
| `label.050` | Retry | Phir koshish karein |  |
| `label.051` | Waking up Lumen… | Lumen jaag raha hai… |  |
| `label.052` | Local AI ready (Ollama found) | Local AI taiyaar hai (Ollama mil gaya) |  |
| `label.053` | Local AI not found: using simple mode | Local AI nahi mila: simple mode chal raha hai |  |
| `label.054` | %s of %s (%d%%) | %s / %s (%d%%) |  |
| `label.055` | The game refused that request. | Game ne yeh request nahi maani. |  |
| `label.056` | The NEBULA server stopped answering. | NEBULA server ne jawab dena band kar diya. |  |
| `label.057` | Press Retry to start it again. | Phir se shuru karne ke liye 'Phir koshish karein' dabaiye. |  |
| `label.058` | Start it from the NEBULA folder with: | NEBULA folder se ise aise shuru kijiye: |  |
| `label.059` | then press Retry. | phir 'Phir koshish karein' dabaiye. |  |
| `label.060` | Python wasn't found | Python nahi mila |  |
| `label.061` | NEBULA needs Python 3 to run the game. | Game chalane ke liye NEBULA ko Python 3 chahiye. |  |
| `label.062` | Install it from python.org (tick "Add python.exe to PATH"), or type the full path to python.exe below, then press Retry. | Ise python.org se install kijiye ("Add python.exe to PATH" par tick kijiye), ya neeche python.exe ka poora path likhiye, phir 'Phir koshish karein' dabaiye. |  |
| `label.063` | The NEBULA game files weren't found | NEBULA ki game files nahi mili |  |
| `label.064` | server.py should be in the folder above godot/. Looked for: | server.py godot/ ke upar wale folder mein honi chahiye. Yahan dhoondha: |  |
| `label.065` | Some of NEBULA's files are missing | NEBULA ki kuch files missing hain |  |
| `label.066` | Unzip or install NEBULA again, into a new folder, then start it. Your saved game is kept. Missing: | NEBULA ko ek naye folder mein phir se unzip ya install kijiye, phir shuru kijiye. Aapka saved game rahega. Missing files: |  |
| `label.067` | The AI couldn't start | AI shuru nahi ho paya |  |
| `label.068` | Press Retry. If it keeps happening, restart your PC, or unzip or install NEBULA again. | 'Phir koshish karein' dabaiye. Baar baar aisa ho to PC restart kijiye, ya NEBULA ko phir se unzip ya install kijiye. |  |
| `label.069` | The AI model couldn't be downloaded | AI model download nahi ho paya |  |
| `label.070` | Check the internet connection, then press Retry: the download continues where it stopped. | Internet connection check kijiye, phir 'Phir koshish karein' dabaiye: download wahin se aage badhega jahan ruka tha. |  |
| `label.071` | This PC doesn't meet the AI's needs | Yeh PC AI ki zarooratein poori nahi karta |  |
| `label.072` | Close other programs or free up some disk space, then press Retry. See HOW-TO-PLAY.txt for what NEBULA needs. | Dusre programs band kijiye ya disk par jagah banaiye, phir 'Phir koshish karein' dabaiye. NEBULA ko kya chahiye, yeh HOW-TO-PLAY.txt mein dekhiye. |  |
| `label.073` | NEBULA is already running | NEBULA pehle se chal raha hai |  |
| `label.074` | NEBULA is already running in another window (the terminal game or the server). Close it first, then try again. | NEBULA pehle se kisi dusri window mein chal raha hai (terminal game ya server). Pehle use band kijiye, phir koshish kijiye. |  |
| `label.075` | Close the other NEBULA window first. | Pehle dusri NEBULA window band kijiye. |  |
| `label.076` | The terminal game and this window share one save. | Terminal game aur yeh window ek hi save use karte hain. |  |
| `label.077` | Your save couldn't be loaded | Aapka save load nahi ho paya |  |
| `label.078` | The NEBULA server is taking too long | NEBULA server bahut time le raha hai |  |
| `label.079` | It stopped answering while starting. Its last lines: | Shuru hote hue usne jawab dena band kar diya. Uski aakhri lines: |  |
| `label.080` | The NEBULA server didn't start | NEBULA server shuru nahi hua |  |
| `label.081` | Its last lines: | Uski aakhri lines: |  |
