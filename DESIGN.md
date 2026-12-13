
DESIGN doc


User story:
As a dog owner who firstly have a dog as a pet, I want to have an agent to help me to record and produce an documents that includes conditions or symptoms for my dog when it feel different than usual so that I can directly send it to the vet or animal emergency room when they need.


Design:
The input would be the daily observation from the pet owner, like “My pet is having diarrhea this morning.” The agent could read what symptoms and conditions the owner input and to put them to fix fields and rewrite to a readable complete paragraph. For example: what this symptoms happened, what’s the specific contents, and is there any new updates or changing from new record to the old record. When we want to change the symptom, for example, I used to tell my agent that my dog had diarrhea one time; however, a few hours later I told the agent that actually my dog had diarrhea two times, not one time. The agent should find the matching record and to change that contents to new. The user could ask what’s the list time their pet has had that symptom. The agent could understand the question and to find out the answer from pre exist record.
For the input, the user will read the draft first, and to add or change the records after the user click the confirm. And the user can also see the timeline that he saved last time. In this way, when the user wants to go to the vet, the agent can produce a readable English short paragraph from the confirmed record. 


Evaluation:
For the evaluation, we will prepare 3 categories of simulation records. The first is the observation. The second is the change to the old record. The third is the missing of time and information. And we will write the anticipated result for every case. to check whether the agent has saved the correct date and time. And whether will change the records after user click the confirm. And whether the contents include the original information. A specific example is that my pet vomit the wipe today, but I don't know when it swallowed it. The expected contents should only include the vomiting time and tag the unknown for the swallow time.


Token Cost:
For the token cost, we will test two tasks which are to deal with a new observation and to generate a readable paragraph in English and we will record the input and output token and to calculate the costs. We us the formula (619 * 0.30 + 87 * 2.50) / 1000000 = 0.0004032 to find out the final token cost. And generate summary cost 0.


Metrics:
For metrics. We will see how often the user needs to change the dates and times that the agent abstracts. And to see how long that the user needs to wait start from agent generate the paragraph till finish.


Risks:
For the risk, if we assume there's a pre-existing record that my pet vomited yesterday for one time, but I want to change it to actually it happens today. I want to change the same record date from yesterday to today. The agent needs to find out which record I'm trying to fix, and then to find out what I'm trying to fix. While I'm doing this assignment, I found that the agent will use today's record to find the older record. However, the old record is still in yesterday, so it will show no matching record. To solve this, I separate two steps of finding old record and change the date. The system will match the older record and to find out the new date. After user confirm, the system will update the date of that record.