it is for lambda funtion using sqs as tringger 
which have retry(3), DLQ, 


1. do it properly (handle error )
2. handle partically complete task properly like. 
case 1: like if while processing chuck let say if lambda excuation time get over 
then, mark the current task complete and send a new task. ( with start_from upto which task get completed)
case 2: if a chunk get failed it should retry that data source (but not the chucks that get passed )

and after 3 retries it should (handler to DLQ completely )
3. in vector store 
there is no need of advance connection pooling a simple (although we are using RDS-proxy where is our PGvector data is store  and normal also)
but it should not create a new connection for every chunk or every docs

4. (most important point)
like i am using OpenAI as transformer:
(which have 2 limitation like )
- context()
- and (imp.) RateLimiting 

handle it properly
keep in mind it for lambda function 



# i have create a crawling and embedding creation machinisume 

using AWS lambda as the excuation time is limit to 15 min. 
so  have created 
3 lambda
- preprocessing 
- crawler
- embedding 

running asyncly 

i am thing of using 3 sqs queue with DLQ:
q1= preprocessing , q2=crawler , q3= embedding 


like 
backend -(q1)-> preprocessing lambda -(q2)-> crawler lambda -(q3)-> embedding lambda
 if fail then DLQ

1. i want suggestion and configuration for sqs 

like in from backend i am using 
preprocessing_sqs_queue.send_message(
                    QueueUrl=settings.AWS_SQS_QUEUE_URL_LAMBDA,
                    MessageBody=json.dumps(payload),
                )

2. should at time lets say if a task got complete in (lambda) how to send q2, 
 (should i set detention in lambda q2)

3. detailed configuration steps like
    - i want to retry (3)
    - DLQ

4. what is standard partices after a task goes to dlq
5. how to mange logs ( like there are 3 lambda, )


i want a detailed report on this 

